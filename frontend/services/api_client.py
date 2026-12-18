import os
import requests

_raw_url = (
    os.getenv("NEXORA_API_URL")
    or os.getenv("BACKEND_URL")
    or "https://nexora-ai-backend-eozn.onrender.com"
).strip().rstrip("/")
BASE_URL = _raw_url if _raw_url.endswith("/api") else f"{_raw_url}/api"


def check_backend():
    response = requests.get(
        f"{BASE_URL}/health",
        timeout=10
    )

    response.raise_for_status()

    return response.json()
