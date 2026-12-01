from saferise.models.supabase import request


FIELDS = "full_name,email,occupation,education_level"


def get(token, user_id):
    rows = request(
        "GET", "rest/v1/profiles", token=token,
        params={"id": f"eq.{user_id}", "select": FIELDS},
    )
    return rows[0] if rows else None


def update(token, user_id, fields):
    rows = request(
        "PATCH", "rest/v1/profiles", token=token,
        params={"id": f"eq.{user_id}", "select": FIELDS},
        headers={"Prefer": "return=representation"}, json=fields,
    )
    return bool(rows)
