from saferise.models.supabase import request


def redeem(token, code):
    return request(
        "POST",
        "rest/v1/rpc/redeem_saferise_invitation",
        token=token,
        json={"p_token": code},
    )
