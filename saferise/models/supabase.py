import requests
from flask import current_app


class SupabaseError(Exception):
    def __init__(self, status=None):
        self.status = status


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
            raise SupabaseError(response.status_code)
        return response.json() if response.content else None
    except (requests.RequestException, ValueError) as error:
        raise SupabaseError() from error
