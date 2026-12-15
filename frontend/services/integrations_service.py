import requests
from services.api_client import BASE_URL


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def get_google_workspace_status(token: str) -> dict:
    if not token:
        return {"connected": False, "email": None}
    try:
        resp = requests.get(
            f"{BASE_URL}/integrations/google/status",
            headers=_auth_headers(token),
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict):
                return data
    except requests.exceptions.RequestException:
        pass
    return {"connected": False, "email": None}


def get_google_connect_url(token: str) -> str | None:
    if not token:
        return None
    try:
        resp = requests.get(
            f"{BASE_URL}/integrations/google/connect-url",
            headers=_auth_headers(token),
            timeout=10,
        )
        if resp.status_code == 200:
            return (resp.json() or {}).get("auth_url")
    except requests.exceptions.RequestException:
        pass
    return None


def disconnect_google_workspace(token: str) -> bool:
    if not token:
        return False
    try:
        resp = requests.post(
            f"{BASE_URL}/integrations/google/disconnect",
            headers=_auth_headers(token),
            timeout=10,
        )
        return resp.status_code == 200
    except requests.exceptions.RequestException:
        return False
