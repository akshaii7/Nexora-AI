
import requests

from services.api_client import BASE_URL


# ==========================================
# NORMAL REGENERATION
# ==========================================

def regenerate_message(
    conversation_id: int,
    message_id: int,
    access_token: str
):

    return requests.post(

        f"{BASE_URL}/chat/regenerate",

        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        },

        json={
            "conversation_id": conversation_id,
            "message_id": message_id
        },

        timeout=(10, 120)

    )


# ==========================================
# REGENERATE STREAMING TICKET
# ==========================================

def get_regenerate_ticket(
    conversation_id: int,
    message_id: int,
    access_token: str
):

    return requests.post(

        f"{BASE_URL}/chat/regenerate/ticket",

        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        },

        json={
            "conversation_id": conversation_id,
            "message_id": message_id
        },

        timeout=(10, 15)

    )
