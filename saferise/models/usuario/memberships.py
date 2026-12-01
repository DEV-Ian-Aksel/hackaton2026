from datetime import datetime, timezone

from saferise.models.supabase import request


def active(token, user_id):
    now = datetime.now(timezone.utc).isoformat()
    return request(
        "GET",
        "rest/v1/institution_memberships",
        token=token,
        params={
            "select": (
                "id,institution_id,joined_at,"
                "institution:institutions!inner(id,name,valid_from,valid_until,enabled)"
            ),
            "user_id": f"eq.{user_id}",
            "revoked_at": "is.null",
            "institution.enabled": "eq.true",
            "institution.valid_from": f"lte.{now}",
            "institution.valid_until": f"gt.{now}",
            "order": "joined_at.asc,id.asc",
        },
    )


def resources(token, institution_id):
    return request(
        "GET",
        "rest/v1/resources",
        token=token,
        params={
            "select": "id,title,kind,url,route_id,route:routes!inner(id)",
            "institution_id": f"eq.{institution_id}",
            "published": "eq.true",
            "route.published": "eq.true",
            "order": "title.asc,id.asc",
        },
    )


def redeem(token, code):
    return request(
        "POST",
        "rest/v1/rpc/redeem_saferise_invitation",
        token=token,
        json={"p_token": code},
    )


def current(token, user_id):
    memberships = request(
        "GET", "rest/v1/institution_memberships", token=token,
        params={
            "select": "institution:institutions(id,name,enabled,valid_from,valid_until)",
            "user_id": f"eq.{user_id}",
            "revoked_at": "is.null",
            "order": "joined_at.desc",
        },
    )
    now = datetime.now(timezone.utc)
    institutions = [row["institution"] for row in memberships if row["institution"]]
    for institution in institutions:
        start = datetime.fromisoformat(institution["valid_from"])
        end = datetime.fromisoformat(institution["valid_until"])
        institution["active"] = institution["enabled"] and start <= now < end
    return institutions
