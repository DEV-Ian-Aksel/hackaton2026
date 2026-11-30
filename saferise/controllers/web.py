import secrets
from urllib.parse import urlsplit

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from saferise.models import auth, memberships, onboarding
from saferise.models.supabase import SupabaseError


web = Blueprint("web", __name__)


def start_session(data):
    session.clear()
    session["access_token"] = data["access_token"]
    session["user_id"] = data["user"]["id"]


@web.before_request
def check_form_token():
    if request.method == "POST":
        supplied = request.form.get("csrf_token", "").encode()
        expected = session.get("csrf_token", "").encode()
        if not expected or not secrets.compare_digest(supplied, expected):
            abort(400)
    if "access_token" in session and "user_id" not in session:
        session.clear()
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@web.get("/")
def home():
    target = "web.latest_results" if session.get("access_token") else "web.login"
    return redirect(url_for(target))


@web.route("/ingresar", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if not email or not password:
            return render_template("login.html", error="Escribe tu correo y contraseña."), 400

        try:
            data = auth.sign_in(email, password)
        except SupabaseError as error:
            if error.status in (400, 401, 403):
                message = "Revisa tus credenciales y confirma tu correo."
                return render_template("login.html", error=message), 401
            raise

        start_session(data)
        return redirect(url_for("web.latest_results"), code=303)

    return render_template("login.html")


@web.route("/registro", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not email or len(password) < 6:
        message = "Escribe tu correo y una contraseña de al menos seis caracteres."
        return render_template("register.html", error=message), 400

    try:
        data = auth.sign_up(email, password)
    except SupabaseError as error:
        if error.status in (400, 422, 429):
            message = "No se pudo crear la cuenta. Revisa los datos o inténtalo más tarde."
            return render_template("register.html", error=message), error.status
        raise

    if data.get("access_token"):
        start_session(data)
        return redirect(url_for("web.latest_results"), code=303)

    flash("Revisa tu correo para confirmar la cuenta y después inicia sesión.")
    return redirect(url_for("web.login"), code=303)


@web.post("/salir")
def logout():
    session.clear()
    return redirect(url_for("web.login"))


@web.route("/cuestionario", methods=["GET", "POST"])
def questionnaire():
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))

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
            return render_template("questionnaire.html", form=form, selected=selected, error=message), 400

        diagnosis_id = onboarding.submit(token, form["id"], list(selected.values()))
        return redirect(url_for("web.results", diagnosis_id=diagnosis_id), code=303)

    return render_template("questionnaire.html", form=form, selected=selected)


@web.get("/rutas/<int:diagnosis_id>")
def results(diagnosis_id):
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))

    diagnosis = onboarding.diagnosis(token, session["user_id"], diagnosis_id)
    if diagnosis is None:
        return render_template("status.html", message="Diagnóstico no disponible."), 404
    routes = onboarding.assigned_routes(token, diagnosis_id)
    return render_template("results.html", diagnosis=diagnosis, routes=routes)


@web.get("/mis-rutas")
def latest_results():
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))
    diagnosis = onboarding.diagnosis(token, session["user_id"])
    if diagnosis is None:
        return redirect(url_for("web.questionnaire"))
    return redirect(url_for("web.results", diagnosis_id=diagnosis["id"]))


@web.get("/catalogo")
def catalog():
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))
    return render_template("catalog.html", routes=onboarding.catalog(token))


@web.route("/membresia", methods=["GET", "POST"])
def redeem():
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))
    if request.method == "GET":
        return render_template("redeem.html")

    code = request.form.get("code", "").strip()
    if not code:
        return render_template("redeem.html", error="Escribe tu código institucional."), 400
    try:
        memberships.redeem(token, code)
    except SupabaseError as error:
        if error.status in (400, 403, 409):
            message = "No se pudo activar la membresía. Verifica el código con tu institución."
            return render_template("redeem.html", error=message), error.status
        raise
    flash("Membresía activada. Ya puedes consultar los recursos disponibles.")
    return redirect(url_for("web.catalog"), code=303)


@web.app_template_filter("external_url")
def external_url(value):
    try:
        url = urlsplit(value or "")
        if url.scheme in ("http", "https") and url.hostname:
            return url.geturl()
    except ValueError:
        pass
    return None


@web.errorhandler(SupabaseError)
def handle_supabase_error(error):
    if error.status == 401 and session.get("access_token"):
        session.clear()
        flash("Tu sesión caducó. Vuelve a iniciar sesión.")
        return redirect(url_for("web.login"))
    if error.status == 400 and request.endpoint == "web.questionnaire" and request.method == "POST":
        return render_template("status.html", message="No se pudo guardar el cuestionario. Revisa tus respuestas."), 400
    return render_template("status.html", message="No se pudo completar la operación con Supabase."), 502
