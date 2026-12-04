import requests

BASE_URL = "http://127.0.0.1:8000/api"


def check_backend():
    response = requests.get(
        f"{BASE_URL}/health",
        timeout=10
    )

    response.raise_for_status()

    return response.json()