from datetime import datetime, timezone
from urllib.parse import urlsplit
from uuid import UUID

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from saferise.controllers.seguridad import start_session
from saferise.models import auth
from saferise.models.administrador import dashboard
from saferise.models.administrador_organizacion.dashboard import RESOURCE_KINDS
from saferise.models.supabase import SupabaseError


administrador = Blueprint("administrador", __name__)
LOGIN = "administrador.login"
HOME = "administrador.inicio"
SECTION = "administrador.section"
LOGIN_TEMPLATE = "administrador/login.html"
SECTIONS = (
    ("resumen", "Resumen", "map"), ("instituciones", "Instituciones", "user"),
    ("catalogo", "Rutas y recursos", "work"), ("puntos", "Puntos Violeta", "pin"),
    ("cuestionario", "Cuestionario", "heart"),
    ("auditoria", "Auditoría", "shield"),
)
INSTITUTION_FIELDS = "id,name,valid_from,valid_until,seat_limit,enabled"


@administrador.before_request
def require_admin():
    if request.endpoint == LOGIN:
        return None
    g.admin_token = session.get("access_token")
    if not g.admin_token:
        return redirect(url_for(LOGIN), code=303)
    if not dashboard.has_role(g.admin_token, session["user_id"]):
        return render_template("status.html", message="Esta cuenta no tiene acceso a la administración general."), 403
    return None


@administrador.route("/ingresar", methods=["GET", "POST"])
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
    if not dashboard.has_role(data["access_token"], data["user"]["id"]):
        return render_template(LOGIN_TEMPLATE, email=email, error="Esta cuenta no tiene acceso a la administración general."), 403
    start_session(data, area=administrador.name)
    return redirect(url_for(HOME), code=303)


@administrador.get("/")
def inicio():
    return section("resumen")


@administrador.get("/<any(instituciones,catalogo,puntos,cuestionario,auditoria):page>")
def section(page):
    token = g.admin_token
    context = {}
    if page == "resumen":
        context["stats"] = dashboard.rpc(token, "saferise_admin_overview")
    elif page == "instituciones":
        context["institutions"] = dashboard.rows(token, "institutions", INSTITUTION_FIELDS, order="name,id")
    elif page == "catalogo":
        context.update(
            routes=dashboard.rows(token, "routes", "id,title,description,category_id,published,recommendation_band", order="title,id"),
            categories=dashboard.rows(token, "diagnosis_categories", "id,name", order="name,id"),
            resources=dashboard.rows(token, "resources", "id,title,kind,url,route_id,institution_id,published,institutions(name)", order="published.asc,id.desc"),
            kinds=RESOURCE_KINDS,
        )
    elif page == "puntos":
        context["points"] = dashboard.rows(token, "violet_points", "id,name,address,hours,published", order="name,id")
    elif page == "cuestionario":
        questionnaires = dashboard.rows(
            token, "questionnaires",
            "id,title,description,version,is_active,scoring_mode,questions(id,position,category_id,question_text,is_required,question_options(position,option_text,score))",
            order="is_active.desc,version.desc,id.desc",
        )
        try:
            context["categories"] = dashboard.rows(token, "diagnosis_categories", "id,name,is_active", order="name,id")
            context["questionnaire_management_ready"] = True
        except SupabaseError as error:
            if error.code not in {"42703", "PGRST204"}:
                raise
            current_app.logger.warning(
                "questionnaire_migration_pending request_id=%s endpoint=%s code=%s",
                getattr(g, "request_id", "unknown"), request.endpoint, error.code,
            )
            context["categories"] = dashboard.rows(token, "diagnosis_categories", "id,name", order="name,id")
            for category in context["categories"]:
                category["is_active"] = True
            context["questionnaire_management_ready"] = False
        first_active = next((item for item in context["categories"] if item.get("is_active")), None)
        context["new_questions"] = [{
            "category_id": first_active["id"] if first_active else None,
            "text": "", "required": True,
            "options": [
                {"text": "No por ahora", "score": 0},
                {"text": "Me interesa explorar", "score": 1},
                {"text": "Es una prioridad", "score": 2},
            ],
        }]
        for item in questionnaires:
            item["editor_questions"] = [
                {
                    "category_id": question.get("category_id"), "text": question["question_text"],
                    "required": question.get("is_required", True),
                    "options": [
                        {"text": option["option_text"], "score": option["score"]}
                        for option in sorted(question.get("question_options", []), key=lambda row: row["position"])
                    ],
                }
                for question in sorted(item.get("questions", []), key=lambda row: row["position"])
            ]
        context["questionnaires"] = questionnaires
    else:
        context["events"] = dashboard.rows(token, "saferise_admin_events", "id,actor_id,entity,entity_id,operation,occurred_at", order="id.desc", limit=50)
    return render_template("administrador/inicio.html", page=page, sections=SECTIONS, **context)


def feedback(page, message):
    flash(message)
    return redirect(url_for(SECTION, page=page), code=303)


def submit(page, operation, success):
    try:
        saved = operation()
    except SupabaseError as error:
        if error.status not in (400, 403, 404, 409, 422):
            raise
        saved = False
    return feedback(page, success if saved else "No se guardó el cambio. Verifica los datos y vuelve a intentarlo.")


@administrador.post("/instituciones")
@administrador.post("/instituciones/<uuid:institution_id>")
def save_institution(institution_id=None):
    name = request.form.get("name", "").strip()
    try:
        start = datetime.strptime(request.form.get("valid_from", ""), "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        end = datetime.strptime(request.form.get("valid_until", ""), "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
        seats = int(request.form.get("seat_limit", ""))
        if not name or len(name) > 160 or end <= start or not 1 <= seats <= 2147483647:
            raise ValueError
    except ValueError:
        return feedback("instituciones", "Revisa el nombre, el cupo y las fechas de la licencia.")
    values = dict(name=name, valid_from=start.isoformat(), valid_until=end.isoformat(), seat_limit=seats, enabled="enabled" in request.form)
    return submit("instituciones", lambda: dashboard.save(g.admin_token, "institutions", values, institution_id), "Institución guardada.")


@administrador.post("/instituciones/<uuid:institution_id>/administradores")
def assign_institution_admin(institution_id):
    email = request.form.get("email", "").strip()
    action = request.form.get("action")
    if not email or len(email) > 254 or "@" not in email or action not in ("assign", "remove"):
        return feedback("instituciones", "Indica el correo de una cuenta existente.")
    success = "Administración institucional asignada." if action == "assign" else "Asignación institucional retirada."
    return submit("instituciones", lambda: dashboard.rpc(
        g.admin_token, "saferise_admin_institution_assignment",
        p_institution=str(institution_id), p_email=email, p_enabled=action == "assign",
    ), success)


@administrador.post("/rutas")
@administrador.post("/rutas/<int:route_id>")
def save_route(route_id=None):
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    category = request.form.get("category_id", type=int)
    if not 1 <= len(title) <= 180 or not category or len(description) > 1200:
        return feedback("catalogo", "Revisa el título, la descripción y el área.")
    values = dict(title=title, description=description, category_id=category, published="published" in request.form)
    band = request.form.get("recommendation_band")
    if band is not None:
        if band not in ("any", "medium", "high"):
            return feedback("catalogo", "Selecciona una prioridad válida.")
        values["recommendation_band"] = band
    return submit("catalogo", lambda: dashboard.save(g.admin_token, "routes", values, route_id), "Ruta guardada.")


@administrador.post("/recursos")
def create_resource():
    title = request.form.get("title", "").strip()
    kind = request.form.get("kind")
    route_id = request.form.get("route_id", type=int)
    url = request.form.get("url", "").strip()
    try:
        link = urlsplit(url)
        if link.scheme != "https" or not link.hostname or link.username or len(url) > 2048 or any(char.isspace() for char in url):
            raise ValueError
    except ValueError:
        return feedback("catalogo", "Escribe un enlace HTTPS válido.")
    if not 1 <= len(title) <= 180 or kind not in RESOURCE_KINDS or not route_id:
        return feedback("catalogo", "Revisa el título, el tipo y la ruta del recurso.")
    values = dict(title=title, kind=kind, route_id=route_id, url=url, published="published" in request.form)
    return submit("catalogo", lambda: dashboard.save(g.admin_token, "resources", values), "Recurso guardado.")


@administrador.post("/recursos/<int:resource_id>/publicacion")
def publish_resource(resource_id):
    action = request.form.get("action")
    if action not in ("publish", "unpublish"):
        return feedback("catalogo", "Selecciona un estado válido.")
    return submit("catalogo", lambda: dashboard.save(
        g.admin_token, "resources", {"published": action == "publish"}, resource_id),
        "Recurso publicado." if action == "publish" else "Recurso devuelto a borrador.",
    )


@administrador.post("/puntos")
@administrador.post("/puntos/<int:point_id>")
def save_point(point_id=None):
    values = {field: request.form.get(field, "").strip() for field in ("name", "address", "hours")}
    if not 1 <= len(values["name"]) <= 160 or not 1 <= len(values["address"]) <= 220 or len(values["hours"]) > 160:
        return feedback("puntos", "Revisa el nombre, la dirección y el horario.")
    values["published"] = "published" in request.form
    return submit("puntos", lambda: dashboard.save(g.admin_token, "violet_points", values, point_id), "Punto Violeta guardado.")


@administrador.post("/cuestionario/<int:questionnaire_id>/activar")
def activate_questionnaire(questionnaire_id):
    return submit("cuestionario", lambda: dashboard.rpc(
        g.admin_token, "saferise_admin_activate_questionnaire", p_questionnaire=questionnaire_id,
    ), "Cuestionario activado.")


@administrador.post("/cuestionario/<int:questionnaire_id>/desactivar")
def deactivate_questionnaire(questionnaire_id):
    return submit("cuestionario", lambda: dashboard.rpc(
        g.admin_token, "saferise_admin_deactivate_questionnaire", p_questionnaire=questionnaire_id,
    ), "Cuestionario desactivado.")


@administrador.post("/cuestionario/guardar")
def save_questionnaire():
    import json

    questionnaire_id = request.form.get("questionnaire_id", type=int)
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    try:
        questions = json.loads(request.form.get("questions_json", ""))
        if (not title or len(title) > 180 or len(description) > 1200
                or not isinstance(questions, list) or not 1 <= len(questions) <= 100):
            raise ValueError
        for question in questions:
            if (not isinstance(question, dict) or type(question.get("category_id")) is not int
                    or not isinstance(question.get("text"), str) or not question["text"].strip()
                    or not isinstance(question.get("options"), list) or not 2 <= len(question["options"]) <= 10
                    or ("required" in question and type(question["required"]) is not bool)):
                raise ValueError
            for option in question["options"]:
                if (not isinstance(option, dict) or not isinstance(option.get("text"), str)
                        or not option["text"].strip() or type(option.get("score")) is not int
                        or option["score"] not in (0, 1, 2)):
                    raise ValueError
    except (ValueError, TypeError, json.JSONDecodeError):
        return feedback("cuestionario", "Revisa los datos y el formato JSON de preguntas y opciones.")
    return submit("cuestionario", lambda: dashboard.rpc(
        g.admin_token, "saferise_admin_save_questionnaire",
        p_questionnaire=questionnaire_id, p_title=title, p_description=description,
        p_questions=questions,
    ), "Cuestionario guardado como borrador. Actívalo cuando esté listo.")


@administrador.post("/cuestionario/areas")
def save_diagnosis_category():
    category_id = request.form.get("category_id", type=int)
    name = request.form.get("name", "").strip()
    if not name or len(name) > 100:
        return feedback("cuestionario", "Escribe un nombre de área de hasta 100 caracteres.")
    action = request.form.get("action", "save")
    if action != "save":
        return feedback("cuestionario", "Acción de área inválida.")
    enabled = "is_active" in request.form or category_id is None
    return submit("cuestionario", lambda: dashboard.rpc(
        g.admin_token, "saferise_admin_save_category", p_category=category_id, p_name=name,
        p_enabled=enabled,
    ), "Área temática guardada.")
