from pathlib import Path
from html import escape
from uuid import uuid4

import requests
import streamlit as st
import streamlit.components.v1 as components

from services.chat_service import send_message
from services.auth_service import get_current_user

from services.conversation_service import (
    get_conversations,
    get_conversation,
    rename_conversation,
    delete_conversation
)

from utils.session import is_authenticated, logout


# ==========================================
# CUSTOM CHAT COMPONENT
# ==========================================

_chat_component = components.declare_component(
    "nexora_chat_ui",
    path=str(Path(__file__).parent / "nexora_chat_ui")
)


def show_workspace():

    logged_in = is_authenticated()

    user_name = "Guest User"
    user_email = "Not signed in"

    # ==========================================
    # GET CURRENT USER
    # ==========================================

    if logged_in:

        try:

            response = get_current_user(
                st.session_state["access_token"]
            )

            if response.status_code == 200:

                user_data = response.json()

                user_name = user_data.get(
                    "name", "User"
                )

                user_email = user_data.get(
                    "email", ""
                )

                st.session_state["auth_view"] = None

            elif response.status_code in (401, 403):

                logout()
                return

            else:

                logged_in = False

        except Exception:

            logged_in = False

    st.session_state.setdefault(
        "profile_menu_open", False
    )

    initials = "".join(
        p[0] for p in user_name.split()[:2]
    ).upper() or "GU"

    # ==========================================
    # FULL SCREEN UI STYLING
    # ==========================================

    st.html("""
    <style>

        #MainMenu,
        header,
        footer,
        [data-testid="stToolbar"],
        [data-testid="stSidebar"] {
            display: none !important;
        }

        .stApp,
        [data-testid="stAppViewContainer"],
        .main .block-container {
            padding: 0 !important;
            margin: 0 !important;
            max-width: 100vw !important;
            height: 100vh !important;
            overflow: hidden !important;
            background-color: #06070c !important;
        }

        iframe {
            position: fixed !important;
            inset: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            border: none !important;
            z-index: 1 !important;
        }

        .st-key-profile_dock_trigger {
            position: fixed !important;
            bottom: 20px !important;
            left: 22px !important;
            z-index: 99999 !important;
            width: auto !important;
        }

        .st-key-profile_dock_trigger button {
            background: rgba(15, 18, 28, 0.88) !important;
            backdrop-filter: blur(16px) !important;
            -webkit-backdrop-filter: blur(16px) !important;
            border: 1px solid rgba(255,255,255,0.14) !important;
            color: #f4f5f9 !important;
            border-radius: 14px !important;
            padding: 8px 15px !important;
            font-size: 13.5px !important;
            font-weight: 500 !important;
            box-shadow: 0 10px 30px rgba(0,0,0,0.72) !important;
            transition: all 0.2s ease !important;
        }

        .st-key-profile_dock_trigger button:hover {
            background: rgba(28,32,48,0.96) !important;
            border-color: rgba(139,92,246,0.55) !important;
            color: #ffffff !important;
        }

        .st-key-profile_popover_card {
            position: fixed !important;
            bottom: 72px !important;
            left: 22px !important;
            width: 245px !important;
            z-index: 100000 !important;
            background: rgba(18,20,30,0.95) !important;
            backdrop-filter: blur(22px) !important;
            -webkit-backdrop-filter: blur(22px) !important;
            border: 1px solid rgba(255,255,255,0.14) !important;
            border-radius: 18px !important;
            padding: 12px !important;
            box-shadow: 0 20px 50px rgba(0,0,0,0.88) !important;
        }

        .st-key-profile_popover_card button {
            width: 100% !important;
            justify-content: flex-start !important;
            background: transparent !important;
            border: none !important;
            color: #e2e8f0 !important;
            border-radius: 10px !important;
            padding: 7px 12px !important;
            font-size: 13px !important;
            text-align: left !important;
        }

        .st-key-profile_popover_card button:hover {
            background: rgba(255,255,255,0.08) !important;
            color: #ffffff !important;
        }

        .nx-profile-info {
            padding: 4px 8px 10px;
            border-bottom: 1px solid rgba(255,255,255,0.08);
            margin-bottom: 6px;
            overflow: hidden;
        }

        .nx-profile-name {
            color: #ffffff;
            font-weight: 600;
            font-size: 13.5px;
            margin-bottom: 4px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

        .nx-profile-email {
            color: #8a8f9e;
            font-size: 11.5px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }

    </style>
    """)

    # ==========================================
    # PROFILE MENU
    # ==========================================

    if st.session_state["profile_menu_open"]:

        with st.container(key="profile_popover_card"):

            if logged_in:

                st.html(
                    f'<div class="nx-profile-info">'
                    f'<div class="nx-profile-name">'
                    f'{escape(user_name)}'
                    f'</div>'
                    f'<div class="nx-profile-email">'
                    f'{escape(user_email)}'
                    f'</div>'
                    f'</div>'
                )

                if st.button(
                    "👤  Profile",
                    key="pop_profile"
                ):

                    st.toast(
                        f"Logged in as {user_name}"
                    )

                if st.button(
                    "⚙️  Settings",
                    key="pop_settings"
                ):

                    st.toast(
                        "Settings panel coming soon"
                    )

                st.html(
                    '<hr style="'
                    'margin:6px 0;'
                    'border-color:rgba(255,255,255,0.08);'
                    '">'
                )

                if st.button(
                    "↪  Log out",
                    key="pop_logout"
                ):

                    st.session_state[
                        "profile_menu_open"
                    ] = False

                    logout()
                    return

            else:

                st.html(
                    '<div class="nx-profile-info">'
                    '<div class="nx-profile-name">'
                    'Nexora AI Account'
                    '</div>'
                    '<div class="nx-profile-email">'
                    'Sign in to save chats &amp; use tools'
                    '</div>'
                    '</div>'
                )

                if st.button(
                    "🔑  Log in",
                    key="pop_login"
                ):

                    st.session_state[
                        "profile_menu_open"
                    ] = False

                    st.session_state[
                        "auth_view"
                    ] = "login"

                    st.rerun()

                if st.button(
                    "✨  Sign up",
                    key="pop_signup"
                ):

                    st.session_state[
                        "profile_menu_open"
                    ] = False

                    st.session_state[
                        "auth_view"
                    ] = "register"

                    st.rerun()

    # ==========================================
    # PROFILE BUTTON
    # ==========================================

    trigger_label = (
        f"🟢  {user_name}"
        if logged_in
        else "👤  Log in / Account"
    )

    if st.button(
        trigger_label,
        key="profile_dock_trigger"
    ):

        st.session_state["profile_menu_open"] = (
            not st.session_state["profile_menu_open"]
        )

        st.rerun()

    # ==========================================
    # PERSISTENT CHAT SESSION
    # ==========================================

    owner = (
        st.session_state.get("access_token")
        if logged_in
        else None
    )

    if st.session_state.get("nx_chat_owner") != owner:

        st.session_state["nx_chat_owner"] = owner

        st.session_state["nx_messages"] = []

        st.session_state["nx_chat_events"] = []

        st.session_state["nx_conversation_id"] = None

        st.session_state["nx_last_event_id"] = None

        st.session_state["nx_event_error"] = ""

        st.session_state["nx_component_id"] = (
            uuid4().hex
        )

    st.session_state.setdefault(
        "nx_conversation_id", None
    )

    st.session_state.setdefault(
        "nx_last_event_id", None
    )

    st.session_state.setdefault(
        "nx_event_error", ""
    )

    st.session_state.setdefault(
        "nx_component_id", uuid4().hex
    )

    messages = st.session_state.setdefault(
        "nx_messages", []
    )

    # ==========================================
    # LOAD SAVED CONVERSATIONS
    # ==========================================

    conversations = []

    history_error = ""

    if logged_in:

        try:

            history_response = get_conversations(
                access_token=st.session_state[
                    "access_token"
                ]
            )

            if history_response.status_code == 200:

                data = history_response.json()

                if isinstance(data, list):

                    conversations = [

                        {
                            "id": item["id"],
                            "title": item.get(
                                "title", "New Chat"
                            )
                        }

                        for item in data

                        if isinstance(item, dict)

                        and type(item.get("id")) is int

                        and item["id"] > 0

                    ]

                else:

                    history_error = (
                        "Invalid chat history response."
                    )

            elif history_response.status_code == 401:

                logout()
                return

            elif history_response.status_code == 403:

                history_error = "Access denied."

            else:

                history_error = (
                    "Unable to load chat history."
                )

        except requests.exceptions.Timeout:

            history_error = (
                "Chat history request timed out."
            )

        except (
            requests.exceptions.RequestException,
            ValueError
        ):

            history_error = (
                "Unable to load chat history."
            )

    # ==========================================
    # RENDER CUSTOM CHAT COMPONENT
    # ==========================================

    event = _chat_component(

        user_state={
            "loggedIn": logged_in,
            "name": user_name,
            "email": user_email,
            "initials": initials
        },

        messages=messages,

        conversations=conversations,

        active_conversation_id=st.session_state.get(
            "nx_conversation_id"
        ),

        last_event_id=st.session_state.get(
            "nx_last_event_id"
        ),

        event_error=st.session_state.get(
            "nx_event_error", ""
        ),

        history_error=history_error,

        key=(
            "nexora_chat_workspace_"
            + st.session_state["nx_component_id"]
        ),

        default=None

    )

    # ==========================================
    # VALIDATE COMPONENT EVENT
    # ==========================================

    if not isinstance(event, dict):
        return

    if not logged_in:
        return

    action = event.get("action")

    event_id = event.get("event_id")

    allowed_actions = (
        "send_message",
        "new_chat",
        "open_conversation",
        "rename_conversation",
        "delete_conversation"
    )

    if action not in allowed_actions:
        return

    if not isinstance(event_id, str):
        return

    if not event_id or len(event_id) > 128:
        return

    # Prevent duplicate requests

    processed = st.session_state.setdefault(
        "nx_chat_events", []
    )

    if event_id in processed:
        return

    processed.append(event_id)

    st.session_state["nx_last_event_id"] = event_id

    st.session_state["nx_event_error"] = ""

    # ==========================================
    # CONVERSATION MANAGEMENT
    # ==========================================

    if action in (
        "open_conversation",
        "rename_conversation",
        "delete_conversation"
    ):

        conversation_id = event.get(
            "conversation_id"
        )

        access_token = st.session_state[
            "access_token"
        ]

        try:

            # Validate conversation ID

            if (
                type(conversation_id) is not int
                or conversation_id <= 0
            ):

                raise ValueError(
                    "Invalid conversation ID."
                )

            # ==================================
            # OPEN SAVED CONVERSATION
            # ==================================

            if action == "open_conversation":

                response = get_conversation(

                    conversation_id=conversation_id,

                    access_token=access_token

                )

                if response.status_code == 200:

                    data = response.json()

                    if (
                        not isinstance(data, dict)
                        or data.get("id") != conversation_id
                    ):

                        raise ValueError(
                            "Invalid conversation response."
                        )

                    saved_messages = data.get(
                        "messages"
                    )

                    if not isinstance(
                        saved_messages, list
                    ):

                        raise ValueError(
                            "Invalid messages response."
                        )

                    restored_messages = []

                    for item in saved_messages:

                        if not isinstance(item, dict):
                            continue

                        role = item.get("role")

                        content = item.get("content")

                        if role not in (
                            "user", "assistant"
                        ):
                            continue

                        if not isinstance(content, str):
                            continue

                        restored_messages.append({

                            "role": (
                                "user"
                                if role == "user"
                                else "ai"
                            ),

                            "content": content

                        })

                    st.session_state[
                        "nx_messages"
                    ] = restored_messages

                    st.session_state[
                        "nx_conversation_id"
                    ] = conversation_id

            # ==================================
            # RENAME CONVERSATION
            # ==================================

            elif action == "rename_conversation":

                title = event.get("title")

                if not isinstance(title, str):

                    raise ValueError(
                        "Invalid conversation title."
                    )

                title = title.strip()

                if not title or len(title) > 255:

                    raise ValueError(
                        "Title must contain 1 to 255 characters."
                    )

                response = rename_conversation(

                    conversation_id=conversation_id,

                    title=title,

                    access_token=access_token

                )

                if response.status_code == 200:

                    st.toast(
                        "Conversation renamed successfully."
                    )

            # ==================================
            # DELETE CONVERSATION
            # ==================================

            elif action == "delete_conversation":

                if event.get("confirmed") is not True:

                    raise ValueError(
                        "Delete confirmation is required."
                    )

                response = delete_conversation(

                    conversation_id=conversation_id,

                    access_token=access_token

                )

                if response.status_code == 200:

                    # Reset workspace only if
                    # the deleted chat is currently open

                    if (
                        st.session_state.get(
                            "nx_conversation_id"
                        ) == conversation_id
                    ):

                        st.session_state[
                            "nx_messages"
                        ] = []

                        st.session_state[
                            "nx_conversation_id"
                        ] = None

                    st.toast(
                        "Conversation deleted successfully."
                    )

            # ==================================
            # HANDLE API STATUS
            # ==================================

            if response.status_code == 401:

                logout()
                return

            if response.status_code == 404:

                st.session_state["nx_event_error"] = (
                    "Conversation not found."
                )

            elif response.status_code == 403:

                st.session_state["nx_event_error"] = (
                    "Access denied."
                )

            elif response.status_code == 409:

                st.session_state["nx_event_error"] = (
                    "Conversation could not be updated."
                )

            elif response.status_code != 200:

                st.session_state["nx_event_error"] = (
                    "Unable to complete conversation action."
                )

        except requests.exceptions.Timeout:

            st.session_state["nx_event_error"] = (
                "Request timed out. Check chat history before retrying."
            )

        except requests.exceptions.RequestException:

            st.session_state["nx_event_error"] = (
                "Unable to connect to the backend."
            )

        except (ValueError, KeyError, TypeError):

            st.session_state["nx_event_error"] = (
                "Invalid conversation data or action."
            )

        st.rerun()
        return

    # ==========================================
    # START NEW CHAT
    # ==========================================

    if action == "new_chat":

        st.session_state["nx_messages"] = []

        st.session_state["nx_conversation_id"] = None

        st.session_state["nx_event_error"] = ""

        st.rerun()
        return

    # ==========================================
    # VALIDATE USER MESSAGE
    # ==========================================

    message = event.get("message")

    if not isinstance(message, str):
        return

    message = message.strip()

    if not message or len(message) > 10000:
        return

    # Add user message to workspace

    messages.append({

        "role": "user",

        "content": message

    })

    # ==========================================
    # CALL GEMINI CHAT API
    # ==========================================

    try:

        response = send_message(

            message=message,

            access_token=st.session_state[
                "access_token"
            ],

            history=[],

            conversation_id=st.session_state.get(
                "nx_conversation_id"
            )

        )

        if response.status_code == 401:

            logout()
            return

        if response.status_code == 200:

            result = response.json()

            reply = None

            if isinstance(result, dict):

                conversation_id = result.get(
                    "conversation_id"
                )

                if (
                    type(conversation_id) is int
                    and conversation_id > 0
                ):

                    st.session_state[
                        "nx_conversation_id"
                    ] = conversation_id

                reply = next(

                    (
                        result[key]

                        for key in (
                            "response",
                            "reply",
                            "answer"
                        )

                        if isinstance(
                            result.get(key), str
                        )

                        and result[key].strip()
                    ),

                    None

                )

            if not reply:

                reply = (
                    "Unexpected AI response format."
                )

        elif response.status_code == 403:

            reply = (
                "Access denied. Check your account."
            )

        elif response.status_code == 404:

            reply = (
                "Conversation not found. "
                "Please start a new chat."
            )

        elif response.status_code == 429:

            reply = (
                "AI usage limit reached. "
                "Please try again later."
            )

        elif response.status_code == 502:

            reply = (
                "Gemini AI is temporarily unavailable."
            )

        else:

            reply = (
                "Unable to generate a response."
            )

    except requests.exceptions.Timeout:

        reply = (
            "AI response timed out. "
            "Check your chat history before retrying."
        )

    except requests.exceptions.RequestException:

        reply = (
            "Unable to connect to the Nexora AI backend."
        )

    except ValueError:

        reply = (
            "Invalid response received from the backend."
        )

    # ==========================================
    # DISPLAY AI RESPONSE
    # ==========================================

    messages.append({

        "role": "ai",

        "content": reply

    })

    st.session_state["nx_messages"] = messages

    st.rerun()