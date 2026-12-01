import re
import requests
from flask import current_app


class SupabaseError(Exception):
    def __init__(self, status=None, code=None):
        self.status = status
        self.code = code


def request(method, path, *, token=None, headers=None, **kwargs):
    config = current_app.config
    headers = {**(headers or {}), "apikey": config["SUPABASE_KEY"]}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        response = requests.request(
            method,
            f"{config['SUPABASE_URL'].rstrip('/')}/{path}",
            headers=headers,
            timeout=10,
            allow_redirects=False,
            **kwargs,
        )
        if not 200 <= response.status_code < 300:
            code = None
            try:
                candidate = response.json().get("code")
                if isinstance(candidate, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,32}", candidate):
                    code = candidate
            except (ValueError, AttributeError):
                pass
            raise SupabaseError(response.status_code, code)
        return response.json() if response.content else None
    except requests.RequestException as error:
        raise SupabaseError(code="NETWORK") from error
    except ValueError as error:
        raise SupabaseError(code="INVALID_RESPONSE") from error
