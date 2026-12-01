from datetime import datetime, timezone
from math import ceil
from secrets import token_urlsafe
from urllib.parse import urlsplit
from uuid import UUID

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from saferise.controllers.seguridad import start_session
from saferise.models import auth
from saferise.models.administrador_organizacion import dashboard
from saferise.models.supabase import SupabaseError


administrador_organizacion = Blueprint("administrador_organizacion", __name__)
LOGIN = "administrador_organizacion.login"
HOME = "administrador_organizacion.inicio"
LOGIN_TEMPLATE = "administrador_organizacion/login.html"
NO_ASSIGNMENT = "Tu cuenta aún no administra ninguna organización. Pide a la administración de SafeRise que te asigne una."
SECTIONS = {
    "resumen": ("Resumen", "map"),
    "invitaciones": ("Invitaciones", "lock"),
    "accesos": ("Accesos de miembros", "user"),
    "recursos": ("Recursos institucionales", "work"),
    "licencia": ("Licencia", "shield"),
}


@administrador_organizacion.before_request
def require_institution_admin():
    if request.endpoint == LOGIN:
        return None
    g.token = session.get("access_token")
    if not g.token:
        return redirect(url_for(LOGIN), code=303)
    try:
        g.institutions = dashboard.institutions(g.token, session["user_id"])
    except SupabaseError as error:
        if error.status == 401:
            session.clear()
            return redirect(url_for(LOGIN), code=303)
        raise
    if not g.institutions:
        return render_template("status.html", message=NO_ASSIGNMENT), 403
    requested = request.args.get("organizacion")
    selected = requested or session.get("admin_institution")
    institution = next((item for item in g.institutions if item["id"] == selected), None)
    if requested is not None and institution is None:
        abort(403)
    g.institution = institution or g.institutions[0]
    if session.get("admin_institution") != g.institution["id"]:
        session["admin_institution"] = g.institution["id"]
    return None


@administrador_organizacion.route("/ingresar", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template(LOGIN_TEMPLATE)
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not email or not password:
        return render_template(LOGIN_TEMPLATE, email=email, error="Escribe tu correo y contraseña."), 400
    try:
        data = auth.sign_in(email, password)
    except SupabaseError as error:
        if error.status in (400, 401, 403):
            return render_template(LOGIN_TEMPLATE, email=email, error="Revisa tus datos de acceso."), 401
        raise
    if not dashboard.institutions(data["access_token"], data["user"]["id"]):
        return render_template(LOGIN_TEMPLATE, email=email, error=NO_ASSIGNMENT), 403
    start_session(data, area=administrador_organizacion.name)
    return redirect(url_for(HOME), code=303)


def dashboard_redirect(section, message):
    flash(message)
    return redirect(url_for(HOME, organizacion=g.institution["id"], seccion=section), code=303)


def license_status(institution, start, end, now):
    if not institution["enabled"]:
        return "Deshabilitada"
    if now < start:
        return "Próxima"
    if now >= end:
        return "Vencida"
    return "Vigente"


@administrador_organizacion.get("/")
def inicio():
    section = request.args.get("seccion", "resumen")
    if section not in SECTIONS:
        abort(404)
    institution = g.institution
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(institution["valid_from"])
    end = datetime.fromisoformat(institution["valid_until"])
    status = license_status(institution, start, end, now)
    active = status == "Vigente"
    institution_id = institution["id"]
    context = {}
    if section in ("resumen", "invitaciones", "licencia"):
        context["stats"] = dashboard.license_stats(g.token, institution_id)
    if section in ("resumen", "recursos"):
        context["resources"] = dashboard.institutional_resources(g.token, institution_id)
    if section == "recursos":
        context["routes"] = dashboard.published_routes(g.token)
    if section == "accesos":
        context["accesses"] = dashboard.member_accesses(g.token, institution_id)
    return render_template(
        "administrador_organizacion/inicio.html", institution=institution, kinds=dashboard.RESOURCE_KINDS,
        section=section, sections=SECTIONS, days_left=ceil((end - now).total_seconds() / 86400) if active else 0,
        license_active=active, license_state=status,
        license_start=start.astimezone(timezone.utc).strftime("%d/%m/%Y"),
        license_end=end.astimezone(timezone.utc).strftime("%d/%m/%Y"),
        invitation_deadline=end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"),
        **context,
    )


def mutate(rpc, section, success, **values):
    try:
        result = dashboard.institution_rpc(g.token, g.institution["id"], rpc, **values)
    except SupabaseError as error:
        if error.status in (400, 403, 404, 409, 422):
            return dashboard_redirect(section, "No se pudo completar la operación. Revisa los datos y la licencia.")
        raise
    if rpc == "create_saferise_invitation":
        session["csrf_token"] = token_urlsafe(32)
        return render_template("administrador_organizacion/invitacion.html", code=result, institution=g.institution)
    return dashboard_redirect(section, success)


@administrador_organizacion.post("/invitaciones")
def create_invitation():
    institution = g.institution
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(institution["valid_from"])
    end = datetime.fromisoformat(institution["valid_until"])
    if license_status(institution, start, end, now) != "Vigente":
        return dashboard_redirect("invitaciones", "Necesitas una licencia vigente para crear invitaciones.")
    try:
        expires = datetime.strptime(request.form.get("expires_at", ""), "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        uses = int(request.form.get("uses", ""))
        if not now < expires <= end or not 1 <= uses <= institution["seat_limit"]:
            raise ValueError
    except ValueError:
        return dashboard_redirect("invitaciones", "Selecciona un vencimiento dentro de la licencia y un número de usos dentro del cupo.")
    return mutate("create_saferise_invitation", "invitaciones", "", p_expires_at=expires.isoformat(), p_uses=uses)


@administrador_organizacion.post("/invitaciones/revocar")
def revoke_invitation():
    code = request.form.get("code", "").strip()
    if not code or len(code) > 256:
        return dashboard_redirect("invitaciones", "Escribe el código completo de la invitación.")
    return mutate("revoke_saferise_invitation", "invitaciones", "El código indicado ya no se puede usar en esta organización.", p_token=code)


@administrador_organizacion.post("/accesos/<uuid:membership_id>/revocar")
def revoke_access(membership_id: UUID):
    return mutate("revoke_saferise_membership", "accesos", "Acceso revocado.", p_membership=str(membership_id))


@administrador_organizacion.post("/recursos")
@administrador_organizacion.route("/recursos/<int:resource_id>/editar", methods=["GET", "POST"])
def resource_form(resource_id=None):
    institution_id = g.institution["id"]
    routes = dashboard.published_routes(g.token)
    if request.method == "GET":
        draft = dashboard.draft_resource(g.token, institution_id, resource_id)
        if not draft:
            abort(404)
        return render_template("administrador_organizacion/recurso.html", draft=draft, routes=routes, kinds=dashboard.RESOURCE_KINDS)

    values = {field: request.form.get(field, "").strip() for field in ("title", "kind", "url")}
    try:
        values["route_id"] = int(request.form.get("route_id", ""))
        link = urlsplit(values["url"])
        if link.scheme != "https" or not link.hostname or link.username or any(char.isspace() for char in values["url"]):
            raise ValueError
    except ValueError:
        return dashboard_redirect("recursos", "Selecciona una ruta y escribe un enlace HTTPS válido.")
    if not 1 <= len(values["title"]) <= 180 or values["kind"] not in dashboard.RESOURCE_KINDS:
        return dashboard_redirect("recursos", "Revisa el título y el tipo de recurso.")
    if values["route_id"] not in {route["id"] for route in routes}:
        return dashboard_redirect("recursos", "Selecciona una ruta publicada.")
    try:
        if resource_id is None:
            dashboard.propose_resource(g.token, institution_id, values)
        elif not dashboard.update_draft(g.token, institution_id, resource_id, values):
            abort(404)
    except SupabaseError as error:
        if error.status in (400, 403, 409, 422):
            return dashboard_redirect("recursos", "No se pudo guardar el borrador.")
        raise
    return dashboard_redirect("recursos", "Borrador guardado para revisión.")
