from datetime import datetime, timezone
from math import ceil

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from saferise.models.usuario import memberships, onboarding, profile as profiles

usuario_organizacion = Blueprint("usuario_organizacion", __name__)


@usuario_organizacion.get("/")
def inicio():
    token = session.get("access_token")
    if not token:
        return redirect(url_for("web.login"))

    user_id = session["user_id"]
    available = memberships.active(token, user_id)
    if not available:
        session.pop("member_institution", None)
        flash("No tienes una membresía institucional vigente. Puedes activar un código institucional.")
        return redirect(url_for("web.redeem"))

    requested_id = request.args.get("institucion")
    selected_id = requested_id or session.get("member_institution")
    selected = next((item for item in available if item["institution_id"] == selected_id), None)
    if requested_id and selected is None:
        abort(404)
    selected = selected or available[0]
    if session.get("member_institution") != selected["institution_id"]:
        session["member_institution"] = selected["institution_id"]

    institution = selected["institution"]
    expires_at = datetime.fromisoformat(institution["valid_until"].replace("Z", "+00:00"))
    days_remaining = max(0, ceil((expires_at - datetime.now(timezone.utc)).total_seconds() / 86400))
    profile = profiles.get(token, user_id)
    diagnosis = onboarding.diagnosis(token, user_id)
    diagnosis_date = (
        datetime.fromisoformat(diagnosis["generated_at"].replace("Z", "+00:00")).strftime("%d/%m/%Y")
        if diagnosis else None
    )
    routes = onboarding.assigned_routes(token, diagnosis) if diagnosis else []

    return render_template(
        "usuario_organizacion/inicio.html",
        profile=profile,
        institutions=available,
        institution=institution,
        selected_id=selected["institution_id"],
        license_expires=expires_at.strftime("%d/%m/%Y"),
        license_days=days_remaining,
        diagnosis=diagnosis,
        diagnosis_date=diagnosis_date,
        routes=routes,
        institutional_resources=memberships.resources(token, selected["institution_id"]),
    )
