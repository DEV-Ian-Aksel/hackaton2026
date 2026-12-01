from saferise.models.supabase import request


def sign_up(email, password, full_name="", *, purpose="", location=""):
    metadata = {"full_name": full_name}
    if purpose:
        metadata["purpose"] = purpose
    if location:
        metadata["location"] = location
    return request(
        "POST", "auth/v1/signup",
        json={"email": email, "password": password, "data": metadata},
    )


def sign_in(email, password):
    return request(
        "POST",
        "auth/v1/token",
        params={"grant_type": "password"},
        json={"email": email, "password": password},
    )


def change_password(token, current_password, new_password):
    return request(
        "PUT", "auth/v1/user", token=token,
        json={"current_password": current_password, "password": new_password},
    )
