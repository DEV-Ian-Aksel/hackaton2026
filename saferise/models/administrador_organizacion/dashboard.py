from saferise.models.supabase import SupabaseError, request


RESOURCE_KINDS = {
    "guide": "Guía", "support": "Apoyo", "community": "Comunidad",
    "mentoring": "Mentoría", "training": "Capacitación", "funding": "Financiamiento",
    "opportunity": "Oportunidad",
}


def institutions(token, user_id):
    rows = request(
        "GET", "rest/v1/institution_admins", token=token,
        params={"user_id": f"eq.{user_id}", "select": "institutions(id,name,valid_from,valid_until,enabled,seat_limit)"},
    )
    return sorted(
        (row["institutions"] for row in rows if row["institutions"]),
        key=lambda institution: (institution["name"].casefold(), institution["id"]),
    )


def institution_rpc(token, institution_id, name, **values):
    return request(
        "POST", f"rest/v1/rpc/{name}", token=token,
        json={"p_institution": institution_id, **values},
    )


def license_stats(token, institution_id):
    stats = institution_rpc(token, institution_id, "saferise_institution_stats")
    if not stats:
        raise SupabaseError(403)
    return stats[0]


def member_accesses(token, institution_id):
    return institution_rpc(token, institution_id, "saferise_institution_access")


def institutional_resources(token, institution_id):
    return request(
        "GET", "rest/v1/resources", token=token,
        params={"institution_id": f"eq.{institution_id}", "select": "id,title,kind,url,route_id,published,routes(title)", "order": "id.desc"},
    )


def published_routes(token):
    return request(
        "GET", "rest/v1/routes", token=token,
        params={"published": "eq.true", "select": "id,title", "order": "title"},
    )


def propose_resource(token, institution_id, values):
    request(
        "POST", "rest/v1/resources", token=token,
        json={**values, "institution_id": institution_id, "published": False},
    )


def draft_resource(token, institution_id, resource_id):
    drafts = request("GET", "rest/v1/resources", token=token, params=draft_filter(institution_id, resource_id))
    return drafts[0] if drafts else None


def update_draft(token, institution_id, resource_id, values):
    return request(
        "PATCH", "rest/v1/resources", token=token, params=draft_filter(institution_id, resource_id),
        headers={"Prefer": "return=representation"}, json=values,
    )


def draft_filter(institution_id, resource_id):
    return {"id": f"eq.{resource_id}", "institution_id": f"eq.{institution_id}", "published": "eq.false"}
