from saferise.models.supabase import request


def sign_up(email, password):
    return request(
        "POST", "auth/v1/signup", json={"email": email, "password": password}
    )


def sign_in(email, password):
    return request(
        "POST",
        "auth/v1/token",
        params={"grant_type": "password"},
        json={"email": email, "password": password},
    )
