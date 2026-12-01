from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from saferise.controllers.seguridad import AREA_HOMES, AREA_LOGINS, start_session
from saferise.models import auth, support
from saferise.models.supabase import SupabaseError
from saferise.models.usuario import library, memberships, onboarding, profile as profiles


web = Blueprint("web", __name__)

LOGIN_ENDPOINT = "web.login"
HOME_ENDPOINT = "web.home"
LOGIN_TEMPLATE = "login.html"
REGISTER_TEMPLATE = "register.html"
PASSWORD_TEMPLATE = "usuario/password.html"

PURPOSES = (
    ("empleo", "Emprender o empleo", "Autonomía económica", "work"),
    ("apoyo", "Asesoría o apoyo", "Orientación y acompañamiento", "heart"),
    ("mentoria", "Dar mentoría", "Guiar a otras mujeres", "user"),
)
LOCATIONS = (
    ("tulancingo", "Tulancingo de Bravo"),
    ("hidalgo", "Otro municipio de Hidalgo"),
    ("otro", "Fuera de Hidalgo"),
)


@web.get("/")
def landing():
    if session.get("access_token"):
        return redirect(url_for(AREA_HOMES.get(session.get("area"), HOME_ENDPOINT)))
    return render_template("landing.html")


@web.get("/inicio")
def home():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    if memberships.active(token, session["user_id"]):
        return redirect(url_for("usuario_organizacion.inicio"))
    session.pop("member_institution", None)
    diagnosis = onboarding.diagnosis(token, session["user_id"])
    routes = onboarding.assigned_routes(token, diagnosis) if diagnosis else []
    profile = profiles.get(token, session["user_id"])
    return render_template("usuario/home.html", diagnosis=diagnosis, routes=routes, profile=profile)


@web.route("/ingresar", methods=["GET", "POST"])
def login():
    if request.method == "GET" and session.get("access_token"):
        return redirect(url_for(AREA_HOMES.get(session.get("area"), HOME_ENDPOINT)))
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            return render_template(LOGIN_TEMPLATE, email=email, error="Escribe tu correo y contraseña."), 400

        try:
            data = auth.sign_in(email, password)
        except SupabaseError as error:
            if error.status in (400, 401, 403):
                message = "Revisa tus credenciales y confirma tu correo."
                return render_template(LOGIN_TEMPLATE, email=email, error=message), 401
            raise

        start_session(data)
        return redirect(url_for(HOME_ENDPOINT), code=303)

    return render_template(LOGIN_TEMPLATE)


@web.route("/registro", methods=["GET", "POST"])
def register():
    options = {"purposes": PURPOSES, "locations": LOCATIONS}
    if request.method == "GET":
        if session.get("access_token"):
            return redirect(url_for(AREA_HOMES.get(session.get("area"), HOME_ENDPOINT)))
        return render_template(REGISTER_TEMPLATE, **options)

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    full_name = request.form.get("full_name", "").strip()
    purpose = request.form.get("purpose", "")
    location = request.form.get("location", "")
    fields = {"email": email, "full_name": full_name, "purpose": purpose, "location": location}
    invalid_choice = (
        purpose and purpose not in {option[0] for option in PURPOSES}
        or location and location not in {option[0] for option in LOCATIONS}
    )
    if not email or len(password) < 6 or len(full_name) > 100 or invalid_choice:
        message = "Revisa los datos del formulario e inténtalo de nuevo."
        return render_template(REGISTER_TEMPLATE, error=message, fields=fields, **options), 400

    try:
        data = auth.sign_up(email, password, full_name, purpose=purpose, location=location)
    except SupabaseError as error:
        if error.status in (400, 422, 429):
            message = "No se pudo crear la cuenta. Revisa los datos o inténtalo más tarde."
            return render_template(REGISTER_TEMPLATE, error=message, fields=fields, **options), error.status
        raise

    if data.get("access_token"):
        start_session(data)
        return redirect(url_for(HOME_ENDPOINT), code=303)

    flash("Revisa tu correo para confirmar la cuenta y después inicia sesión.")
    return redirect(url_for(LOGIN_ENDPOINT), code=303)


@web.post("/salir")
def logout():
    area = request.form.get("area", session.get("area"))
    session.clear()
    return redirect(url_for(AREA_LOGINS.get(area, "web.landing")), code=303)


@web.route("/cuestionario", methods=["GET", "POST"])
def questionnaire():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))

    form = onboarding.questionnaire(token)
    if not form or not form["questions"]:
        return render_template("status.html", message="El cuestionario no está disponible."), 404

    selected = {}
    if request.method == "POST":
        if request.form.get("questionnaire_id", type=int) != form["id"]:
            return render_template(
                "usuario/questionnaire.html", form=form, selected=selected,
                error="El diagnóstico se actualizó. Responde la versión que aparece abajo.",
            ), 409
        invalid = False
        for question in form["questions"]:
            question_id = str(question["id"])
            option_id = request.form.get(f"question_{question_id}", "")
            options = {str(option["id"]): option["id"] for option in question["question_options"]}
            if option_id in options:
                selected[question_id] = options[option_id]
            elif option_id or question["is_required"]:
                invalid = True

        if invalid:
            message = "Selecciona una opción válida para cada pregunta obligatoria."
            return render_template("usuario/questionnaire.html", form=form, selected=selected, error=message), 400
        if not selected:
            message = "Selecciona al menos una opción para generar tu diagnóstico."
            return render_template("usuario/questionnaire.html", form=form, selected=selected, error=message), 400

        diagnosis_id = onboarding.submit(token, form["id"], list(selected.values()))
        return redirect(url_for("web.results", diagnosis_id=diagnosis_id), code=303)

    return render_template("usuario/questionnaire.html", form=form, selected=selected)


@web.get("/rutas/<int:diagnosis_id>")
def results(diagnosis_id):
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))

    diagnosis = onboarding.diagnosis(token, session["user_id"], diagnosis_id)
    if diagnosis is None:
        return render_template("status.html", message="Diagnóstico no disponible."), 404
    routes = onboarding.assigned_routes(token, diagnosis)
    return render_template("usuario/results.html", diagnosis=diagnosis, routes=routes, **library_status(token))


@web.get("/mis-rutas")
def latest_results():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    diagnosis = onboarding.diagnosis(token, session["user_id"])
    if diagnosis is None:
        return redirect(url_for("web.questionnaire"))
    return redirect(url_for("web.results", diagnosis_id=diagnosis["id"]))


@web.route("/perfil", methods=["GET", "POST"])
def profile():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    user_id = session["user_id"]
    details = profiles.get(token, user_id)
    diagnosis = onboarding.diagnosis(token, user_id)
    history = onboarding.diagnosis_history(token, user_id)
    if request.method == "POST":
        fields = {field: request.form.get(field, "").strip() for field in ("full_name", "occupation", "education_level")}
        if details is None or any(len(value) > 100 for value in fields.values()):
            updated = False
        else:
            updated = profiles.update(token, user_id, fields)
        if not updated:
            return render_template(
                "usuario/profile.html", details={**(details or {}), **fields}, diagnosis=diagnosis, history=history,
                error="No se pudieron guardar los datos. Revisa los campos.",
            ), 400
        flash("Tu perfil se actualizó.")
        return redirect(url_for("web.profile"), code=303)
    return render_template("usuario/profile.html", details=details, diagnosis=diagnosis, history=history)


@web.route("/perfil/contrasena", methods=["GET", "POST"])
def change_password():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    if request.method == "GET":
        return render_template(PASSWORD_TEMPLATE)

    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirmation = request.form.get("confirmation", "")
    if not current or len(new) < 8 or new != confirmation or current == new:
        message = "Escribe tu contraseña actual y confirma una nueva de al menos ocho caracteres."
        return render_template(PASSWORD_TEMPLATE, error=message), 400
    try:
        auth.change_password(token, current, new)
    except SupabaseError as error:
        if error.status in (400, 403, 422, 429):
            message = "No se pudo cambiar la contraseña. Revisa la actual o vuelve a iniciar sesión e inténtalo de nuevo."
            return render_template(PASSWORD_TEMPLATE, error=message), error.status
        raise
    session.clear()
    flash("Contraseña actualizada. Ingresa con tu nueva contraseña.")
    return redirect(url_for(LOGIN_ENDPOINT), code=303)


@web.get("/apoyo")
def help_page():
    try:
        points = support.violet_points()
    except SupabaseError:
        points = None
    return render_template("help.html", points=points)


@web.get("/catalogo")
def catalog():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    routes = onboarding.catalog(token)
    category = request.args.get("area", "")
    query = request.args.get("q", "").strip()
    categories = sorted({route["category"]["name"] for route in routes if route.get("category")})
    if category in categories:
        routes = [route for route in routes if (route.get("category") or {}).get("name") == category]
    if query:
        needle = query.casefold()
        routes = [
            route for route in routes
            if any(needle in value.casefold() for value in [
                route["title"], route.get("description") or "",
                *(resource["title"] for resource in route["resources"]),
            ])
        ]
    return render_template(
        "usuario/catalog.html", routes=routes, categories=categories, category=category, query=query,
        **library_status(token),
    )


def library_status(token):
    return {
        "saved_ids": {row["resource"]["id"] for row in library.saved_resources(token)},
        "completed_ids": {row["route"]["id"] for row in library.completed_routes(token)},
    }


@web.get("/mi-lista")
def my_library():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    return render_template(
        "usuario/library.html", saved=library.saved_resources(token), completed=library.completed_routes(token),
    )


@web.post("/mi-lista/<any(recurso,ruta):kind>/<int:item_id>")
def change_library(kind, item_id):
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT), code=303)
    action = request.form.get("action")
    if action not in ("add", "remove"):
        return redirect(url_for("web.my_library"), code=303)

    if kind == "recurso":
        table, column = library.SAVED_RESOURCES, "resource_id"
        message = "Recurso guardado." if action == "add" else "Recurso quitado de tu lista."
    else:
        table, column = library.COMPLETED_ROUTES, "route_id"
        message = "Ruta marcada como completada." if action == "add" else "Avance de la ruta restablecido."

    try:
        library.set_entry(token, table, column, item_id, action == "add")
    except SupabaseError as error:
        if error.status not in (400, 403, 404, 409):
            raise
        flash("Este recurso o ruta ya no está disponible.")
        route_id = None
    else:
        flash(message)
        route_id = request.form.get("route_id", type=int)

    source = request.form.get("source")
    anchor = f"ruta-{route_id}" if route_id is not None else None
    if source == "web.catalog":
        target = url_for("web.catalog", q=request.form.get("q") or None, area=request.form.get("area") or None, _anchor=anchor)
    elif source == "web.results" and (diagnosis_id := request.form.get("diagnosis_id", type=int)) is not None and diagnosis_id > 0:
        target = url_for("web.results", diagnosis_id=diagnosis_id, _anchor=anchor)
    else:
        target = url_for("web.my_library")
    return redirect(target, code=303)


@web.route("/membresia", methods=["GET", "POST"])
def redeem():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    if request.method == "GET":
        return render_memberships(token)

    code = request.form.get("code", "").strip()
    if not code or len(code) > 256:
        return render_memberships(token, "Escribe un código institucional válido."), 400
    try:
        institution_id = memberships.redeem(token, code)
    except SupabaseError as error:
        if error.status in (400, 403, 409):
            message = "No se pudo activar la membresía. Verifica el código con tu institución."
            return render_memberships(token, message), error.status
        raise
    flash("Membresía activada. Ya puedes consultar los recursos disponibles.")
    return redirect(url_for("usuario_organizacion.inicio", institucion=institution_id), code=303)


def render_memberships(token, error=None):
    return render_template(
        "usuario/redeem.html", institutions=memberships.current(token, session["user_id"]), error=error,
    )
