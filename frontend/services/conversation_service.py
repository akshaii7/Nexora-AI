import requests

from services.api_client import BASE_URL


def get_headers(access_token: str):

    return {
        "Authorization": f"Bearer {access_token}"
    }


# Get all conversations

def get_conversations(access_token: str):

    return requests.get(
        f"{BASE_URL}/conversations",
        headers=get_headers(access_token),
        timeout=15
    )


# Get single conversation and messages

def get_conversation(
    conversation_id: int,
    access_token: str
):

    return requests.get(
        f"{BASE_URL}/conversations/{conversation_id}",
        headers=get_headers(access_token),
        timeout=15
    )


# Create new conversation

def create_conversation(
    access_token: str,
    title: str = "New Chat"
):

    return requests.post(
        f"{BASE_URL}/conversations",
        json={"title": title},
        headers=get_headers(access_token),
        timeout=15
    )


# Rename conversation

def rename_conversation(
    conversation_id: int,
    title: str,
    access_token: str
):

    return requests.patch(
        f"{BASE_URL}/conversations/{conversation_id}",
        json={"title": title},
        headers=get_headers(access_token),
        timeout=15
    )


# Delete conversation

def delete_conversation(
    conversation_id: int,
    access_token: str
):

    return requests.delete(
        f"{BASE_URL}/conversations/{conversation_id}",
        headers=get_headers(access_token),
        timeout=15
    )