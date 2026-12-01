from saferise.models.supabase import request


ROUTE_FIELDS = "id,title,description,category:diagnosis_categories(name),resources(id,title,url,institution_id,published)"


def questionnaire(token):
    rows = request(
        "GET",
        "rest/v1/questionnaires",
        token=token,
        params={
            "select": (
                "id,title,description,questions(id,position,question_text,is_required,category:diagnosis_categories(name),"
                "question_options(id,position,option_text))"
            ),
            "is_active": "eq.true",
            "order": "created_at.desc,id.desc",
            "limit": 1,
        },
    )
    if not rows:
        return None

    form = rows[0]
    form["questions"].sort(key=lambda question: question["position"])
    for question in form["questions"]:
        question["question_options"].sort(key=lambda option: option["position"])
    return form


def submit(token, questionnaire_id, option_ids):
    return request(
        "POST",
        "rest/v1/rpc/submit_saferise_onboarding",
        token=token,
        json={"p_questionnaire": questionnaire_id, "p_option_ids": option_ids},
    )


def assigned_routes(token, diagnosis_id):
    rows = request(
        "GET",
        "rest/v1/assigned_routes",
        token=token,
        params={
            "select": f"route:routes({ROUTE_FIELDS})",
            "diagnosis_id": f"eq.{diagnosis_id}",
            "route.published": "eq.true",
            "route.resources.published": "eq.true",
            "order": "route_id",
        },
    )
    return [row["route"] for row in rows if row["route"]]


def diagnosis(token, user_id, diagnosis_id=None):
    params = {
        "select": "id,generated_at,engine_version,diagnosis_results(score,priority,category:diagnosis_categories(name))",
        "user_id": f"eq.{user_id}",
        "order": "generated_at.desc,id.desc",
        "limit": 1,
    }
    if diagnosis_id is not None:
        params["id"] = f"eq.{diagnosis_id}"
    rows = request("GET", "rest/v1/diagnoses", token=token, params=params)
    return rows[0] if rows else None


def catalog(token):
    return request(
        "GET",
        "rest/v1/routes",
        token=token,
        params={"select": ROUTE_FIELDS, "published": "eq.true", "resources.published": "eq.true", "order": "title,id"},
    )


def diagnosis_history(token, user_id):
    return request(
        "GET", "rest/v1/diagnoses", token=token,
        params={
            "select": "id,generated_at",
            "user_id": f"eq.{user_id}",
            "order": "generated_at.desc,id.desc",
            "limit": 10,
        },
    )
