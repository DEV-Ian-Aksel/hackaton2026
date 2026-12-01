from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from saferise.controllers.seguridad import start_session
from saferise.models import auth
from saferise.models.supabase import SupabaseError
from saferise.models.usuario import memberships, onboarding, profile as profiles


web = Blueprint("web", __name__)

LOGIN_ENDPOINT = "web.login"
HOME_ENDPOINT = "web.home"
LOGIN_TEMPLATE = "login.html"
REGISTER_TEMPLATE = "register.html"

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
        return redirect(url_for(HOME_ENDPOINT))
    return render_template("landing.html")


@web.get("/inicio")
def home():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    if memberships.active(token, session["user_id"]):
        return redirect(url_for("usuario_organizacion.inicio"))
    diagnosis = onboarding.diagnosis(token, session["user_id"])
    routes = onboarding.assigned_routes(token, diagnosis["id"]) if diagnosis else []
    profile = profiles.get(token, session["user_id"])
    return render_template("usuario/home.html", diagnosis=diagnosis, routes=routes, profile=profile)


@web.route("/ingresar", methods=["GET", "POST"])
def login():
    if request.method == "GET" and session.get("access_token"):
        return redirect(url_for(HOME_ENDPOINT))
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
            return redirect(url_for(HOME_ENDPOINT))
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
    session.clear()
    return redirect(url_for("web.landing"), code=303)


@web.route("/cuestionario", methods=["GET", "POST"])
def questionnaire():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))

    form = onboarding.questionnaire(token)
    if not form:
        return render_template("status.html", message="El cuestionario no está disponible."), 404

    selected = {}
    if request.method == "POST":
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
    routes = onboarding.assigned_routes(token, diagnosis_id)
    return render_template("usuario/results.html", diagnosis=diagnosis, routes=routes)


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
    if request.method == "POST":
        fields = {field: request.form.get(field, "").strip() for field in ("full_name", "occupation", "education_level")}
        if details is None or any(len(value) > 100 for value in fields.values()):
            updated = False
        else:
            updated = profiles.update(token, user_id, fields)
        if not updated:
            return render_template(
                "usuario/profile.html", details={**(details or {}), **fields}, diagnosis=diagnosis,
                error="No se pudieron guardar los datos. Revisa los campos.",
            ), 400
        flash("Tu perfil se actualizó.")
        return redirect(url_for("web.profile"), code=303)
    return render_template("usuario/profile.html", details=details, diagnosis=diagnosis)


@web.get("/apoyo")
def help_page():
    return render_template("help.html")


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
    return render_template("usuario/catalog.html", routes=routes, categories=categories, category=category, query=query)


@web.route("/membresia", methods=["GET", "POST"])
def redeem():
    token = session.get("access_token")
    if not token:
        return redirect(url_for(LOGIN_ENDPOINT))
    if request.method == "GET":
        return render_template("usuario/redeem.html")

    code = request.form.get("code", "").strip()
    if not code:
        return render_template("usuario/redeem.html", error="Escribe tu código institucional."), 400
    try:
        memberships.redeem(token, code)
    except SupabaseError as error:
        if error.status in (400, 403, 409):
            message = "No se pudo activar la membresía. Verifica el código con tu institución."
            return render_template("usuario/redeem.html", error=message), error.status
        raise
    flash("Membresía activada. Ya puedes consultar los recursos disponibles.")
    return redirect(url_for("usuario_organizacion.inicio"), code=303)
