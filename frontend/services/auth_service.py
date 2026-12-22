import requests
from services.api_client import BASE_URL


def register_user(name, email, password):
    payload = {
        "name": name,
        "email": email,
        "password": password
    }
    return requests.post(
        f"{BASE_URL}/auth/register",
        json=payload,
        timeout=15
    )


def login_user(email, password):
    payload = {
        "email": email,
        "password": password
    }
    return requests.post(
        f"{BASE_URL}/auth/login",
        json=payload,
        timeout=15
    )


def verify_email_otp(email, otp, verification_token):
    payload = {
        "email": email,
        "otp": otp,
        "verification_token": verification_token,
    }
    return requests.post(
        f"{BASE_URL}/auth/verify-otp",
        json=payload,
        timeout=15
    )


def resend_email_otp(email, verification_token):
    payload = {
        "email": email,
        "verification_token": verification_token,
    }
    return requests.post(
        f"{BASE_URL}/auth/resend-otp",
        json=payload,
        timeout=15
    )


def get_current_user(access_token):
    headers = {
        "Authorization": f"Bearer {access_token}"
    }
    return requests.get(
        f"{BASE_URL}/auth/me",
        headers=headers,
        timeout=15
    )


def update_user_profile(access_token, payload: dict):
    headers = {
        "Authorization": f"Bearer {access_token}"
    }
    return requests.patch(
        f"{BASE_URL}/auth/profile",
        json=payload,
        headers=headers,
        timeout=15
    )
