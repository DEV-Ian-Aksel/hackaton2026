from flask import Blueprint, render_template

administrador_organizacion = Blueprint("administrador_organizacion", __name__)


@administrador_organizacion.get("/")
def inicio():
    return render_template("administrador_organizacion/inicio.html")
