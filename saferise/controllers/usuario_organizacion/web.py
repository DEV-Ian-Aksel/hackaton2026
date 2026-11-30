from flask import Blueprint, render_template

usuario_organizacion = Blueprint("usuario_organizacion", __name__)


@usuario_organizacion.get("/")
def inicio():
    return render_template("usuario_organizacion/inicio.html")
