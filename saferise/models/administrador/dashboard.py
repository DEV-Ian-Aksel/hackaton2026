from saferise.models.supabase import request


def has_role(token, user_id):
    return bool(rows(token, "user_roles", "id", user_id=f"eq.{user_id}", role="eq.admin", limit=1))


def rows(token, table, fields, **filters):
    return request("GET", f"rest/v1/{table}", token=token, params={"select": fields, **filters})


def rpc(token, name, **values):
    return request("POST", f"rest/v1/rpc/{name}", token=token, json=values)


def save(token, table, values, item_id=None):
    return request(
        "POST" if item_id is None else "PATCH", f"rest/v1/{table}", token=token,
        params={"id": f"eq.{item_id}"} if item_id is not None else None,
        headers={"Prefer": "return=representation"}, json=values,
    )
