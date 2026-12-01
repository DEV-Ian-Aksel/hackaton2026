from datetime import datetime, timezone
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
    requested = request.args.get("organizacion", g.institutions[0]["id"])
    g.institution = next((item for item in g.institutions if item["id"] == requested), None)
    if g.institution is None:
        abort(403)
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
    start_session(data)
    return redirect(url_for(HOME), code=303)


def dashboard_redirect(section, message):
    flash(message)
    return redirect(url_for(HOME, organizacion=g.institution["id"], _anchor=section), code=303)


@administrador_organizacion.get("/")
def inicio():
    institution = g.institution
    stats, accesses, resources = dashboard.overview(g.token, institution["id"])
    now = datetime.now(timezone.utc)
    start = datetime.fromisoformat(institution["valid_from"])
    end = datetime.fromisoformat(institution["valid_until"])
    return render_template(
        "administrador_organizacion/inicio.html", institution=institution, stats=stats,
        accesses=accesses, resources=resources, kinds=dashboard.RESOURCE_KINDS,
        routes=dashboard.published_routes(g.token), days_left=max(0, (end.date() - now.date()).days),
        license_active=institution["enabled"] and start <= now < end,
        invitation_available=institution["enabled"] and now < end and stats["seat_limit"] > 0,
        invitation_deadline=end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M"),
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
    try:
        expires = datetime.strptime(request.form.get("expires_at", ""), "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        uses = int(request.form.get("uses", ""))
        if not datetime.now(timezone.utc) < expires <= datetime.fromisoformat(g.institution["valid_until"]) or not 1 <= uses <= g.institution["seat_limit"]:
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
