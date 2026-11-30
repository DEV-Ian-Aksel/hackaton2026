from flask import Blueprint, render_template

administrador = Blueprint("administrador", __name__)


@administrador.get("/")
def inicio():
    return render_template("administrador/inicio.html")
