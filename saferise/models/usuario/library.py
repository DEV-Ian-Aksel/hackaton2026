from saferise.models.supabase import request


SAVED_RESOURCES = "user_saved_resources"
COMPLETED_ROUTES = "user_completed_routes"


def saved_resources(token):
    return request(
        "GET", f"rest/v1/{SAVED_RESOURCES}", token=token,
        params={
            "select": "resource:resources!inner(id,title,url,institution_id)",
            "resource.published": "eq.true",
            "order": "saved_at.desc,resource_id.desc",
        },
    )


def completed_routes(token):
    return request(
        "GET", f"rest/v1/{COMPLETED_ROUTES}", token=token,
        params={
            "select": "route:routes!inner(id,title),completed_at",
            "route.published": "eq.true",
            "order": "completed_at.desc,route_id.desc",
        },
    )


def set_entry(token, table, column, item_id, enabled):
    if enabled:
        return request(
            "POST", f"rest/v1/{table}", token=token,
            headers={"Prefer": "resolution=ignore-duplicates,return=minimal"},
            json={column: item_id},
        )
    return request(
        "DELETE", f"rest/v1/{table}", token=token,
        params={column: f"eq.{item_id}"},
    )
