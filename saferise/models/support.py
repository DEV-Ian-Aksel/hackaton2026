from saferise.models.supabase import request


def violet_points():
    return request(
        "GET", "rest/v1/violet_points",
        params={"select": "id,name,address,hours", "published": "eq.true", "order": "name,id"},
    )
