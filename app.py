import os
from hashlib import sha256
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from saferise.controllers.administrador.web import administrador
from saferise.controllers.administrador_organizacion.web import administrador_organizacion
from saferise.controllers.seguridad import register_shared
from saferise.controllers.usuario.web import web
from saferise.controllers.usuario_organizacion.web import usuario_organizacion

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

    stylesheet = Path(app.static_folder) / "styles.css"
    app.jinja_env.globals["styles_version"] = sha256(stylesheet.read_bytes()).hexdigest()[:12]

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
