import os

from flask import Flask

from saferise.controllers.web import web


def create_app(config=None):
    app = Flask(__name__, template_folder="saferise/views", static_folder="saferise/static")
    app.config.from_mapping(
        SECRET_KEY=os.getenv("FLASK_SECRET_KEY"),
        SUPABASE_URL=os.getenv("SUPABASE_URL"),
        SUPABASE_KEY=os.getenv("SUPABASE_KEY"),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE") == "1",
    )
    if config:
        app.config.update(config)

    for name in ("SECRET_KEY", "SUPABASE_URL", "SUPABASE_KEY"):
        if not app.config[name]:
            variable = "FLASK_SECRET_KEY" if name == "SECRET_KEY" else name
            raise RuntimeError(f"Configura {variable} en el entorno.")

    app.register_blueprint(web)
    return app
