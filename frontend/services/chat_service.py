import json
import requests

from services.api_client import BASE_URL


# ==========================================
# NORMAL CHAT RESPONSE
# ==========================================

def send_message(
    message: str,
    access_token: str,
    history: list | None = None,
    conversation_id: int | None = None
):

    headers = {
        "Authorization": f"Bearer {access_token}"
    }

    payload = {
        "message": message,
        "conversation_id": conversation_id,
        "history": history or []
    }

    return requests.post(
        f"{BASE_URL}/chat/send",
        json=payload,
        headers=headers,
        timeout=60
    )


# ==========================================
# REAL-TIME STREAMING RESPONSE
# ==========================================

def stream_message(
    message: str,
    access_token: str,
    conversation_id: int | None = None
):

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/x-ndjson"
    }

    payload = {
        "message": message,
        "conversation_id": conversation_id,
        "history": []
    }

    with requests.post(
        f"{BASE_URL}/chat/stream",
        json=payload,
        headers=headers,
        stream=True,
        timeout=(10, 120)
    ) as response:

        response.raise_for_status()

        response.encoding = "utf-8"

        for line in response.iter_lines(
            chunk_size=1,
            decode_unicode=True
        ):

            if not line:
                continue

            event = json.loads(line)

            if not isinstance(event, dict):
                raise ValueError(
                    "Invalid streaming event."
                )

            event_type = event.get("type")

            if event_type == "chunk":

                yield event

            elif event_type == "done":

                yield event

                return

            elif event_type == "error":

                yield event

                return

        yield {
            "type": "error",
            "message": "Streaming connection interrupted."
        }


# ==========================================
# CREATE SECURE STREAMING TICKET
# ==========================================

def get_streaming_ticket(
    message: str,
    access_token: str,
    conversation_id: int | None = None
):

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json"
    }

    payload = {
        "message": message.strip(),
        "conversation_id": conversation_id,
        "history": []
    }

    return requests.post(
        f"{BASE_URL}/chat/ticket",
        json=payload,
        headers=headers,
        timeout=15
    )