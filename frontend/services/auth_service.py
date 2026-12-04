import requests

from services.api_client import BASE_URL


def register_user(name, email, password):

    payload = {
        "name": name,
        "email": email,
        "password": password
    }

    response = requests.post(
        f"{BASE_URL}/auth/register",
        json=payload,
        timeout=15
    )

    return response


def login_user(email, password):

    payload = {
        "email": email,
        "password": password
    }

    response = requests.post(
        f"{BASE_URL}/auth/login",
        json=payload,
        timeout=15
    )

    return response


def get_current_user(access_token):

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    response = requests.get(
        f"{BASE_URL}/auth/me",
        headers=headers,
        timeout=15
    )

    return response