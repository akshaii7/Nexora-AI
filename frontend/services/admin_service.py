import requests

from services.api_client import BASE_URL


# Authorization headers

def get_headers(access_token: str):

    return {
        "Authorization": f"Bearer {access_token}"
    }


# Dashboard statistics

def get_dashboard_stats(access_token: str):

    return requests.get(
        f"{BASE_URL}/admin/dashboard",
        headers=get_headers(access_token),
        timeout=15
    )


# Registered users list

def get_all_users(
    access_token: str,
    offset: int = 0,
    limit: int = 100
):

    return requests.get(
        f"{BASE_URL}/admin/users",
        headers=get_headers(access_token),
        params={
            "offset": offset,
            "limit": limit
        },
        timeout=15
    )


# Block user

def block_user(
    access_token: str,
    user_id: int
):

    return requests.patch(
        f"{BASE_URL}/admin/users/{user_id}/block",
        headers=get_headers(access_token),
        timeout=15
    )


# Unblock user

def unblock_user(
    access_token: str,
    user_id: int
):

    return requests.patch(
        f"{BASE_URL}/admin/users/{user_id}/unblock",
        headers=get_headers(access_token),
        timeout=15
    )


# Delete user

def delete_user(
    access_token: str,
    user_id: int
):

    return requests.delete(
        f"{BASE_URL}/admin/users/{user_id}",
        headers=get_headers(access_token),
        timeout=15
    )