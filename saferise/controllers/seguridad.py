import secrets
from urllib.parse import urlsplit

from flask import abort, flash, g, redirect, render_template, request, session, url_for

from saferise.models.supabase import SupabaseError

AREA_LOGINS = {"administrador": "administrador.login", "administrador_organizacion": "administrador_organizacion.login"}
AREA_HOMES = {"administrador": "administrador.inicio", "administrador_organizacion": "administrador_organizacion.inicio"}


def start_session(data, area="web"):
    session.clear()
    session["access_token"] = data["access_token"]
    session["user_id"] = data["user"]["id"]
    session["area"] = area


def register_shared(app):
    @app.before_request
    def assign_request_id_and_keep_roles_in_area():
        g.request_id = secrets.token_hex(8)
        area = session.get("area")
        if (request.blueprint == "web" and area in AREA_HOMES
                and request.endpoint not in {"web.landing", "web.login", "web.register", "web.logout", "web.help_page"}):
            return redirect(url_for(AREA_HOMES[area]), code=303)

    @app.after_request
    def prevent_personal_page_cache(response):
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.before_request
    def check_form_token():
        if request.method == "POST":
            supplied = request.form.get("csrf_token", "").encode()
            expected = session.get("csrf_token", "").encode()
            if not expected or not secrets.compare_digest(supplied, expected):
                if request.endpoint in ("web.login", "web.register", *AREA_LOGINS.values()):
                    flash("El formulario caducó. Vuelve a ingresar tus datos.")
                    return redirect(url_for(request.endpoint), code=303)
                abort(400)
        if "access_token" in session and "user_id" not in session:
            session.clear()
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)

    @app.template_filter("external_url")
    def external_url(value):
        try:
            url = urlsplit(value or "")
            if url.scheme in ("http", "https") and url.hostname:
                return url.geturl()
        except ValueError:
            pass
        return None

    @app.errorhandler(SupabaseError)
    def handle_supabase_error(error):
        request_id = getattr(g, "request_id", "unknown")
        app.logger.warning(
            "supabase_failure request_id=%s endpoint=%s status=%s code=%s",
            request_id, request.endpoint or "unknown", error.status or "network", error.code or "unspecified",
        )
        if error.status == 401 and session.get("access_token"):
            area = request.blueprint if request.blueprint in AREA_LOGINS else session.get("area")
            session.clear()
            flash("Tu sesión caducó. Vuelve a iniciar sesión.")
            login_endpoint = AREA_LOGINS.get(area, "web.login")
            return redirect(url_for(login_endpoint))
        if error.status == 400 and request.endpoint == "web.questionnaire" and request.method == "POST":
            message, status = "No se pudo guardar el cuestionario. Revisa tus respuestas.", 400
        else:
            message, status = "No se pudo completar la operación con Supabase.", 502
        return render_status(message, status, request_id)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        from werkzeug.exceptions import HTTPException

        if isinstance(error, HTTPException):
            return error
        request_id = getattr(g, "request_id", "unknown")
        app.logger.exception(
            "unhandled_error request_id=%s endpoint=%s",
            request_id, request.endpoint or "unknown",
        )
        return render_status("Ocurrió un error inesperado. El equipo puede buscar el detalle con la referencia mostrada.", 500, request_id)


def render_status(message, status, request_id):
    area = session.get("area")
    endpoint = AREA_HOMES.get(area, "web.home")
    return render_template(
        "status.html", message=message, back_url=url_for(endpoint), request_id=request_id,
    ), status
