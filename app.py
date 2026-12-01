import logging
import os
from hashlib import sha256
from logging.handlers import RotatingFileHandler
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from saferise.controllers.administrador.web import administrador
from saferise.controllers.administrador_organizacion.web import administrador_organizacion
from saferise.controllers.seguridad import register_shared
from saferise.controllers.usuario.web import web
from saferise.controllers.usuario_organizacion.web import usuario_organizacion


PAGE_STYLESHEETS = (
    "landing",
    "auth",
    "user",
    "support",
    "admin",
    "org-admin",
    "org-user",
    "status",
)


def page_stylesheets_for_endpoint(endpoint):
    if not endpoint:
        return ()
    if endpoint == "web.landing":
        return ("landing", "support")
    if endpoint in {"web.login", "web.register"}:
        return ("auth",)
    if endpoint == "web.help_page":
        return ("support",)
    blueprint = endpoint.partition(".")[0]
    stylesheet = {
        "web": "user",
        "administrador": "admin",
        "administrador_organizacion": "org-admin",
        "usuario_organizacion": "org-user",
    }.get(blueprint)
    return (stylesheet,) if stylesheet else ()

def create_app(config=None):
    load_dotenv()
    app = Flask(
        __name__,
        template_folder="saferise/views",
        static_folder="saferise/static",
    )
    app.config.from_mapping(
        SECRET_KEY=os.getenv("FLASK_SECRET_KEY"),
        SUPABASE_URL=os.getenv("SUPABASE_URL"),
        SUPABASE_KEY=os.getenv("SUPABASE_KEY"),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE") == "1",
    )
    if config:
        app.config.update(config)

    if not app.testing and app.config.get("LOG_TO_FILE", True):
        log_dir = Path(app.root_path) / "logs"
        log_dir.mkdir(exist_ok=True)
        handler = RotatingFileHandler(log_dir / "saferise.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        app.logger.addHandler(handler)
        app.logger.setLevel(logging.INFO)

    static_root = Path(app.static_folder)
    css_assets = {"base": static_root / "styles.css"}
    css_assets.update({name: static_root / "pages" / f"{name}.css" for name in PAGE_STYLESHEETS})
    app.jinja_env.globals["css_versions"] = {
        name: sha256(path.read_bytes()).hexdigest()[:12]
        for name, path in css_assets.items()
    }
    app.jinja_env.globals["page_stylesheets_for_endpoint"] = page_stylesheets_for_endpoint
    app.jinja_env.globals["styles_version"] = app.jinja_env.globals["css_versions"]["base"]

    for name in ("SECRET_KEY", "SUPABASE_URL", "SUPABASE_KEY"):
        if not app.config[name]:
            variable = "FLASK_SECRET_KEY" if name == "SECRET_KEY" else name
            raise RuntimeError(f"Configura {variable} en el entorno.")

    register_shared(app)
    app.register_blueprint(web)
    app.register_blueprint(usuario_organizacion, url_prefix="/usuario-organizacion")
    app.register_blueprint(administrador_organizacion, url_prefix="/administrador-organizacion")
    app.register_blueprint(administrador, url_prefix="/administrador")
    return app


if __name__ == "__main__":
    create_app().run()
