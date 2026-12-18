from services.regenerate_service import get_regenerate_ticket

from pathlib import Path
from uuid import uuid4
from time import monotonic

import requests
import streamlit as st
import streamlit.components.v1 as components

from services.chat_service import (
    send_message,
    get_streaming_ticket
)

from services.api_client import BASE_URL
from services.integrations_service import (
    disconnect_google_workspace,
    get_google_connect_url,
    get_google_workspace_status,
)
from services.auth_service import (
    get_current_user,
    update_user_profile
)

from services.conversation_service import (
    get_conversations,
    get_conversation,
    rename_conversation,
    delete_conversation
)

from utils.session import (
    is_authenticated,
    logout,
    switch_account,
    start_add_account,
    upsert_saved_account
)


# ==========================================
# CUSTOM CHAT COMPONENT
# ==========================================

_chat_component = components.declare_component(
    "nexora_chat_ui",
    path=str(Path(__file__).parent / "nexora_chat_ui")
)

NX_PROFILE_CACHE_TTL = 30
NX_HISTORY_CACHE_TTL = 15


def invalidate_history_cache():
    st.session_state.pop("nx_history_cache", None)


def reset_workspace_cache(token):
    if st.session_state.get("nx_cache_owner") != token:
        st.session_state.pop("nx_profile_cache", None)
        st.session_state.pop("nx_history_cache", None)
        st.session_state["nx_cache_owner"] = token


def show_workspace():

    logged_in = is_authenticated()

    token = (
        st.session_state.get("access_token")
        if logged_in else None
    )

    reset_workspace_cache(token)

    user_name = "Guest User"
    user_email = "Not signed in"
    user_phone = ""
    user_avatar = ""

    # ==========================================
    # GET CURRENT USER - SESSION CACHE
    # ==========================================

    if logged_in:
        try:
            cached = st.session_state.get("nx_profile_cache")

            if (
                isinstance(cached, dict)
                and isinstance(cached.get("data"), dict)
                and isinstance(cached.get("time"), (int, float))
                and monotonic() - cached["time"] < NX_PROFILE_CACHE_TTL
            ):
                user_data = cached["data"]
            else:
                response = get_current_user(token)

                if response.status_code in (401, 403):
                    logout()
                    return

                response.raise_for_status()
                user_data = response.json()

                if not isinstance(user_data, dict):
                    raise ValueError("Invalid user response.")

                st.session_state["nx_profile_cache"] = {
                    "data": user_data,
                    "time": monotonic()
                }
                st.session_state["user"] = user_data
                upsert_saved_account(user_data, token)

            user_name = user_data.get("name", "User")
            user_email = user_data.get("email", "")
            user_phone = user_data.get("phone") or ""
            user_avatar = user_data.get("avatar_url") or ""
            st.session_state["auth_view"] = None

        except (
            requests.exceptions.RequestException,
            ValueError,
            TypeError,
            KeyError
        ):
            fallback_user = st.session_state.get("user")
            if isinstance(fallback_user, dict) and fallback_user.get("email"):
                user_data = fallback_user
                st.session_state["nx_profile_cache"] = {
                    "data": user_data,
                    "time": monotonic()
                }
                user_name = user_data.get("name", "User")
                user_email = user_data.get("email", "")
                user_phone = user_data.get("phone") or ""
                user_avatar = user_data.get("avatar_url") or ""
                st.session_state["auth_view"] = None
            else:
                st.error(
                    "Unable to verify your session. "
                    "Please refresh and try again."
                )
                return

    initials = "".join(
        p[0] for p in user_name.split()[:2]
    ).upper() or "GU"

    saved_accounts = [
        {
            "name": acc.get("name", "User"),
            "email": acc.get("email", ""),
            "initials": "".join(p[0] for p in str(acc.get("name", "U")).split()[:2]).upper() or "U"
        }
        for acc in st.session_state.get("nx_saved_accounts", [])
        if isinstance(acc, dict) and acc.get("email")
    ]

    # ==========================================
    # FULL SCREEN UI STYLING (NO FLOATING PILL)
    # ==========================================

    st.html("""
    <style>
        [data-testid="stAppViewContainer"] [data-stale="true"] {
            opacity: 1 !important;
        }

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
            height: 100dvh !important;
            min-height: 100dvh !important;
            overflow: hidden !important;
            background-color: #06070c !important;
        }

        iframe {
            position: fixed !important;
            inset: 0 !important;
            width: 100vw !important;
            height: 100vh !important;
            height: 100dvh !important;
            border: none !important;
            z-index: 1 !important;
        }
    div[data-testid="stIFrame"],
div[data-testid="stIFrame"] > iframe,
iframe[title*="nexora_chat_ui"] {
    background-color: #050507 !important;
    margin-top: 0 !important;
    padding-top: 0 !important;
}
</style>
    """)

    # ==========================================
    # PERSISTENT CHAT SESSION
    # ==========================================

    owner = (
        st.session_state.get("access_token")
        if logged_in else None
    )

    if st.session_state.get("nx_chat_owner") != owner:
        st.session_state["nx_chat_owner"] = owner
        st.session_state["nx_stream_ticket"] = None
        st.session_state["nx_messages"] = []
        st.session_state["nx_chat_events"] = []
        st.session_state["nx_conversation_id"] = None
        st.session_state["nx_last_event_id"] = None
        st.session_state["nx_event_error"] = ""
        st.session_state["nx_component_id"] = uuid4().hex

    st.session_state.setdefault("nx_conversation_id", None)
    st.session_state.setdefault("nx_last_event_id", None)
    st.session_state.setdefault("nx_event_error", "")
    st.session_state.setdefault("nx_component_id", uuid4().hex)
    st.session_state.setdefault("nx_pinned_ids", [])
    st.session_state.setdefault("nx_projects", [
        {"id": "proj_nexora", "name": "Nexora AI", "chat_ids": []},
        {"id": "proj_general", "name": "Personal Workspace", "chat_ids": []}
    ])

    messages = st.session_state.setdefault("nx_messages", [])

    # ==========================================
    # LOAD SAVED CONVERSATIONS - SESSION CACHE
    # ==========================================

    stream_pending = bool(st.session_state.get("nx_stream_ticket"))
    conversations = []
    history_error = ""
    google_workspace_state = {"connected": False, "email": None}
    google_connect_url = ""

    if logged_in:
        cached_history = st.session_state.get("nx_history_cache")
        need_history = not (
            cached_history
            and (stream_pending or monotonic() - cached_history["time"] < NX_HISTORY_CACHE_TTL)
        )
        if not need_history:
            conversations = cached_history["data"]

        gw_cache = st.session_state.get("nx_gw_status_cache")
        gw_url_cache = st.session_state.get("nx_gw_connect_url_cache")
        need_status = bool(token) and not (gw_cache and gw_cache.get("token") == token and (monotonic() - gw_cache.get("time", 0) < 20))
        if not need_status and gw_cache:
            google_workspace_state = gw_cache["data"]
        need_url = bool(token) and (not google_workspace_state.get("connected")) and not (
            gw_url_cache and gw_url_cache.get("token") == token and (monotonic() - gw_url_cache.get("time", 0) < 300)
        )
        if not need_url and not google_workspace_state.get("connected") and gw_url_cache:
            google_connect_url = gw_url_cache.get("url") or ""

        if need_history or need_status or need_url:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=3) as pool:
                f_hist = pool.submit(get_conversations, access_token=token) if need_history else None
                f_status = pool.submit(get_google_workspace_status, token) if need_status else None
                f_url = pool.submit(get_google_connect_url, token) if need_url else None

                if f_hist is not None:
                    try:
                        history_response = f_hist.result()
                        if history_response.status_code == 401:
                            logout()
                            return
                        if history_response.status_code == 403:
                            invalidate_history_cache()
                            history_error = "Access denied."
                        elif history_response.status_code == 200:
                            data = history_response.json()
                            if not isinstance(data, list):
                                raise ValueError("Invalid history response.")
                            conversations = [
                                {"id": item["id"], "title": item.get("title", "New Chat")}
                                for item in data
                                if isinstance(item, dict) and type(item.get("id")) is int and item["id"] > 0
                            ]
                            st.session_state["nx_history_cache"] = {"data": conversations, "time": monotonic()}
                        else:
                            history_error = "Unable to load chat history."
                    except requests.exceptions.Timeout:
                        history_error = "Chat history request timed out."
                    except requests.exceptions.RequestException:
                        history_error = "Backend unavailable. Please check that the backend server is running."
                    except (ValueError, TypeError):
                        history_error = "Unable to load chat history."

                if f_status is not None:
                    google_workspace_state = f_status.result()
                    st.session_state["nx_gw_status_cache"] = {"token": token, "data": google_workspace_state, "time": monotonic()}

                if f_url is not None:
                    fetched_url = f_url.result() or ""
                    st.session_state["nx_gw_connect_url_cache"] = {"token": token, "url": fetched_url, "time": monotonic()}
                    if not google_workspace_state.get("connected"):
                        google_connect_url = fetched_url

    # ==========================================
    # RENDER CUSTOM CHAT COMPONENT
    # ==========================================

    event = _chat_component(
        user_state={
            "loggedIn": logged_in,
            "name": user_name,
            "email": user_email,
            "phone": user_phone,
            "avatarUrl": user_avatar,
            "initials": initials,
            "plan": "",
            "accounts": saved_accounts
        },
        messages=messages,
        conversations=conversations,
        pinned_ids=st.session_state.get("nx_pinned_ids", []),
        projects=st.session_state.get("nx_projects", []),
        active_conversation_id=st.session_state.get("nx_conversation_id"),
        last_event_id=st.session_state.get("nx_last_event_id"),
        event_error=st.session_state.get("nx_event_error", ""),
        history_error=history_error,
        stream_ticket=(
            st.session_state.get("nx_stream_ticket")
            if logged_in else None
        ),
        regenerate_stream_url=f"{BASE_URL}/chat/regenerate/stream/ticket",
        stream_url=f"{BASE_URL}/chat/stream/ticket",
        api_base_url=BASE_URL,
        tts_url=f"{BASE_URL}/voice/tts",
        stt_url=f"{BASE_URL}/voice/stt",
        rag_access_token=(token if logged_in else ""),
        logged_out=bool(st.session_state.get("nx_logged_out")),
        clear_stored_token=bool(st.session_state.pop("nx_clear_stored_token", False)),
        google_workspace=google_workspace_state,
        google_connect_url=google_connect_url,
        is_admin=bool(str(((locals().get("user_data") or st.session_state.get("user") or {})).get("role", "")).lower() == "admin" or bool(((locals().get("user_data") or st.session_state.get("user") or {})).get("is_admin"))),
        key="nexora_chat_workspace_main",
        default=None
    )

    # ==========================================
    # VALIDATE COMPONENT EVENT
    # ==========================================

    if not isinstance(event, dict):
        return

    action = event.get("action")
    event_id = event.get("event_id")

    if not isinstance(event_id, str) or not event_id or len(event_id) > 128:
        return

    processed = st.session_state.setdefault("nx_chat_events", [])
    if event_id in processed:
        return
    processed.append(event_id)
    st.session_state["nx_last_event_id"] = event_id
    st.session_state["nx_event_error"] = ""

    # ==========================================
    # AUTH / ACCOUNT SWITCHER EVENTS
    # ==========================================

    if action == "auth_login":
        st.session_state["auth_view"] = "login"
        st.rerun()
        return

    if action == "auth_register":
        st.session_state["auth_view"] = "register"
        st.rerun()
        return

    if action == "open_admin_dashboard":
        st.session_state["_nx_cookie_checked"] = True
        st.session_state["auth_view"] = None
        u_obj = st.session_state.get("user") or {}
        if str(u_obj.get("role", "")).upper() == "ADMIN" or bool(u_obj.get("is_admin")):
            st.session_state["role"] = "ADMIN"
        st.session_state["current_page"] = "admin"
        st.rerun()
        return

    if action == "auth_logout":
        print("DEBUG_AUTH_LOGOUT_TRIGGERED:", event_id)
        logout()
        return

    if action == "restore_session":
        restore_token = event.get("token")
        if isinstance(restore_token, str) and restore_token.strip() and not logged_in and not st.session_state.get("nx_logged_out"):
            try:
                resp = get_current_user(restore_token.strip())
                if resp.status_code == 200:
                    u_data = resp.json()
                    if isinstance(u_data, dict):
                        st.session_state["authenticated"] = True
                        st.session_state["nx_logged_out"] = False
                        st.session_state["access_token"] = restore_token.strip()
                        st.session_state["user"] = u_data
                        st.session_state["role"] = u_data.get("role", "USER")
                        st.session_state["auth_view"] = None
                        st.session_state["nx_profile_cache"] = {"data": u_data, "time": monotonic()}
                        st.session_state["current_page"] = "admin" if u_data.get("role") == "ADMIN" else "workspace"
                        st.rerun()
                        return
                elif resp.status_code in (401, 403):
                    st.session_state["nx_clear_stored_token"] = True
                    st.rerun()
                    return
            except Exception:
                pass
        return

    if action == "add_account":
        start_add_account()
        return

    if action == "google_workspace_connect":
        st.session_state.pop("nx_gw_status_cache", None)
        st.rerun()
        return

    if action == "google_workspace_disconnect":
        if logged_in and token:
            disconnect_google_workspace(token)
            st.session_state.pop("nx_gw_status_cache", None)
            st.toast("Google Workspace disconnected.")
            st.rerun()
        return

    if action == "switch_account":
        target_email = str(event.get("email", "")).strip()
        if target_email:
            switched = switch_account(target_email)
            if not switched:
                st.session_state["nx_event_error"] = "Session expired for that account. Please log in again."
                st.rerun()
        return

    if not logged_in:
        return

    # ==========================================
    # UPDATE USER PROFILE (SETTINGS MODAL)
    # ==========================================

    if action == "update_profile":
        payload = {}
        if isinstance(event.get("name"), str) and event["name"].strip():
            payload["name"] = event["name"].strip()
        if isinstance(event.get("email"), str) and event["email"].strip():
            payload["email"] = event["email"].strip()
        if "phone" in event and isinstance(event.get("phone"), str):
            payload["phone"] = event["phone"].strip()
        if "avatar_url" in event and isinstance(event.get("avatar_url"), str):
            payload["avatar_url"] = event["avatar_url"].strip()

        try:
            resp = update_user_profile(token, payload)
            if resp.status_code == 401:
                logout()
                return
            if resp.status_code == 200:
                updated_user = resp.json()
                st.session_state["user"] = updated_user
                st.session_state["nx_profile_cache"] = {
                    "data": updated_user,
                    "time": monotonic()
                }
                upsert_saved_account(updated_user, token)
                st.toast("Profile updated successfully!")
            else:
                detail = "Unable to update profile."
                try:
                    detail = resp.json().get("detail", detail)
                except Exception:
                    pass
                st.session_state["nx_event_error"] = detail
        except requests.exceptions.RequestException:
            st.session_state["nx_event_error"] = "Unable to connect to backend."

        st.rerun()
        return

    allowed_actions = (
        "request_stream_ticket",
        "request_regenerate_ticket",
        "stream_completed",
        "stream_failed",
        "send_message",
        "new_chat",
        "open_conversation",
        "rename_conversation",
        "delete_conversation",
        "toggle_pin_conversation",
        "create_project",
        "delete_project",
        "assign_chat_project"
    )

    if action not in allowed_actions:
        return

    # ==========================================
    # PIN / PROJECT SIDEBAR ACTIONS
    # ==========================================

    if action == "toggle_pin_conversation":
        cid = event.get("conversation_id")
        if type(cid) is int and cid > 0:
            pinned = list(st.session_state.get("nx_pinned_ids", []))
            if cid in pinned:
                pinned.remove(cid)
            else:
                pinned.insert(0, cid)
            st.session_state["nx_pinned_ids"] = pinned
        st.rerun()
        return

    if action == "create_project":
        name = str(event.get("name", "")).strip()
        if name and len(name) <= 60:
            projects = list(st.session_state.get("nx_projects", []))
            projects.append({
                "id": "proj_" + uuid4().hex[:8],
                "name": name,
                "chat_ids": []
            })
            st.session_state["nx_projects"] = projects
        st.rerun()
        return

    if action == "delete_project":
        pid = event.get("project_id")
        projects = [
            p for p in st.session_state.get("nx_projects", [])
            if p.get("id") != pid
        ]
        st.session_state["nx_projects"] = projects
        st.rerun()
        return

    if action == "assign_chat_project":
        cid = event.get("conversation_id")
        pid = event.get("project_id")
        if type(cid) is int and cid > 0 and isinstance(pid, str):
            projects = []
            for p in st.session_state.get("nx_projects", []):
                chat_ids = [x for x in p.get("chat_ids", []) if x != cid]
                if p.get("id") == pid:
                    chat_ids.insert(0, cid)
                projects.append({**p, "chat_ids": chat_ids})
            st.session_state["nx_projects"] = projects
        st.rerun()
        return

    # ==========================================
    # NX REGENERATE WORKSPACE
    # ==========================================

    if action == "request_regenerate_ticket":
        conversation_id = event.get("conversation_id")
        message_id = event.get("message_id")

        try:
            if (
                type(conversation_id) is not int
                or conversation_id <= 0
                or type(message_id) is not int
                or message_id <= 0
            ):
                raise ValueError("Invalid message.")

            if conversation_id != st.session_state.get("nx_conversation_id"):
                raise ValueError("Conversation mismatch.")

            if st.session_state.get("nx_stream_ticket"):
                raise ValueError("Generation already pending.")

            messages = st.session_state.get("nx_messages", [])

            if (
                not messages
                or messages[-1].get("id") != message_id
                or messages[-1].get("role") != "ai"
            ):
                raise ValueError("Invalid regenerate target.")

            response = get_regenerate_ticket(
                conversation_id=conversation_id,
                message_id=message_id,
                access_token=st.session_state["access_token"]
            )

            if response.status_code == 401:
                logout()
                return

            if response.status_code == 200:
                data = response.json()
                ticket = data.get("ticket")

                if not isinstance(ticket, str) or not ticket:
                    raise ValueError("Invalid ticket.")

                st.session_state["nx_stream_ticket"] = {
                    "request_id": event_id,
                    "ticket": ticket,
                    "mode": "regenerate",
                    "conversation_id": conversation_id,
                    "message_id": message_id,
                    "expires_in": data.get("expires_in", 60)
                }
            else:
                st.session_state["nx_event_error"] = "Unable to authorize regeneration."

        except (
            requests.exceptions.RequestException,
            ValueError,
            TypeError,
            AttributeError
        ):
            st.session_state["nx_event_error"] = "Unable to obtain regenerate ticket."

        st.rerun()
        return

    if action == "request_stream_ticket":
        st.session_state["nx_stream_ticket"] = None
        message = event.get("message")

        if (
            not isinstance(message, str)
            or not message.strip()
            or len(message.strip()) > 10000
        ):
            st.session_state["nx_event_error"] = "Invalid message."
            st.rerun()
            return

        message = message.strip()
        rag_cid = event.get("rag_conversation_id")
        if isinstance(rag_cid, int) and rag_cid > 0:
            st.session_state["nx_messages"] = [] if event.get("new_chat") else st.session_state.get("nx_messages", [])
            st.session_state["nx_conversation_id"] = int(rag_cid)
            invalidate_history_cache()
        elif event.get("new_chat"):
            st.session_state["nx_messages"] = []
            st.session_state["nx_conversation_id"] = None
        conversation_id = st.session_state.get("nx_conversation_id")

        try:
            response = get_streaming_ticket(
                message=message,
                access_token=st.session_state["access_token"],
                conversation_id=conversation_id
            )

            if response.status_code == 401:
                logout()
                return

            if response.status_code == 200:
                data = response.json()
                ticket = data.get("ticket")

                if not isinstance(ticket, str) or not ticket:
                    raise ValueError("Invalid ticket response.")

                st.session_state["nx_stream_ticket"] = {
                    "request_id": event_id,
                    "ticket": ticket,
                    "message": message,
                    "conversation_id": conversation_id,
                    "expires_in": data.get("expires_in", 60)
                }
            else:
                st.session_state["nx_event_error"] = "Unable to authorize streaming."

        except (
            requests.exceptions.RequestException,
            ValueError,
            TypeError,
            AttributeError
        ):
            st.session_state["nx_event_error"] = "Unable to obtain streaming ticket."

        st.rerun()
        return

    # ==========================================
    # STREAMING COMPLETED
    # ==========================================

    if action == "stream_completed":
        ticket_state = st.session_state.get("nx_stream_ticket")
        request_id = event.get("request_id")

        if not ticket_state or request_id != ticket_state["request_id"]:
            st.session_state["nx_event_error"] = "Streaming request mismatch."
            st.rerun()
            return

        conversation_id = event.get("conversation_id")
        st.session_state["nx_stream_ticket"] = None

        if type(conversation_id) is not int or conversation_id <= 0:
            st.session_state["nx_event_error"] = "Invalid completed conversation."
            st.rerun()
            return

        invalidate_history_cache()

        expected_id = ticket_state.get("conversation_id")
        if expected_id is not None and conversation_id != expected_id:
            st.session_state["nx_event_error"] = "Conversation mismatch."
            st.rerun()
            return

        try:
            response = get_conversation(
                conversation_id=conversation_id,
                access_token=st.session_state["access_token"]
            )

            if response.status_code == 401:
                logout()
                return

            response.raise_for_status()
            data = response.json()

            if data.get("id") != conversation_id:
                raise ValueError("Invalid conversation response.")

            saved_messages = data.get("messages")
            if not isinstance(saved_messages, list):
                raise ValueError("Invalid saved messages.")

            restored_messages = []
            for item in saved_messages:
                if not isinstance(item, dict):
                    continue
                role = item.get("role")
                content = item.get("content")
                if role not in ("user", "assistant") or not isinstance(content, str):
                    continue
                restored_messages.append({
                    "id": item.get("id"),
                    "role": "user" if role == "user" else "ai",
                    "content": content
                })

            st.session_state["nx_messages"] = restored_messages
            st.session_state["nx_conversation_id"] = conversation_id

        except (
            requests.exceptions.RequestException,
            ValueError,
            TypeError,
            AttributeError
        ):
            st.session_state["nx_event_error"] = (
                "Unable to reload saved response. Please check chat history."
            )

        st.rerun()
        return

    # ==========================================
    # STREAMING FAILED OR STOPPED
    # ==========================================

    if action == "stream_failed":
        invalidate_history_cache()
        ticket_state = st.session_state.get("nx_stream_ticket")
        if ticket_state and event.get("request_id") == ticket_state["request_id"]:
            st.session_state["nx_stream_ticket"] = None
        st.rerun()
        return

    # ==========================================
    # CONVERSATION MANAGEMENT
    # ==========================================

    if action in (
        "open_conversation",
        "rename_conversation",
        "delete_conversation"
    ):
        conversation_id = event.get("conversation_id")
        access_token = st.session_state["access_token"]

        try:
            if type(conversation_id) is not int or conversation_id <= 0:
                raise ValueError("Invalid conversation ID.")

            if action == "open_conversation":
                st.session_state["nx_stream_ticket"] = None
                response = get_conversation(
                    conversation_id=conversation_id,
                    access_token=access_token
                )

                if response.status_code == 200:
                    data = response.json()
                    if not isinstance(data, dict) or data.get("id") != conversation_id:
                        raise ValueError("Invalid conversation response.")

                    saved_messages = data.get("messages")
                    if not isinstance(saved_messages, list):
                        raise ValueError("Invalid messages response.")

                    restored_messages = []
                    for item in saved_messages:
                        if not isinstance(item, dict):
                            continue
                        role = item.get("role")
                        content = item.get("content")
                        if role not in ("user", "assistant") or not isinstance(content, str):
                            continue
                        restored_messages.append({
                            "id": item.get("id"),
                            "role": "user" if role == "user" else "ai",
                            "content": content
                        })

                    st.session_state["nx_messages"] = restored_messages
                    st.session_state["nx_conversation_id"] = conversation_id

            elif action == "rename_conversation":
                invalidate_history_cache()
                title = event.get("title")
                if not isinstance(title, str):
                    raise ValueError("Invalid conversation title.")
                title = title.strip()
                if not title or len(title) > 255:
                    raise ValueError("Title must contain 1 to 255 characters.")

                response = rename_conversation(
                    conversation_id=conversation_id,
                    title=title,
                    access_token=access_token
                )

                if response.status_code == 200:
                    st.toast("Conversation renamed successfully.")

            elif action == "delete_conversation":
                invalidate_history_cache()
                if event.get("confirmed") is not True:
                    raise ValueError("Delete confirmation is required.")

                response = delete_conversation(
                    conversation_id=conversation_id,
                    access_token=access_token
                )

                if response.status_code == 200:
                    pinned = [
                        x for x in st.session_state.get("nx_pinned_ids", [])
                        if x != conversation_id
                    ]
                    st.session_state["nx_pinned_ids"] = pinned

                    if st.session_state.get("nx_conversation_id") == conversation_id:
                        st.session_state["nx_messages"] = []
                        st.session_state["nx_conversation_id"] = None

                    st.toast("Conversation deleted successfully.")

            if response.status_code == 401:
                logout()
                return
            if response.status_code == 404:
                st.session_state["nx_event_error"] = "Conversation not found."
            elif response.status_code == 403:
                st.session_state["nx_event_error"] = "Access denied."
            elif response.status_code == 409:
                st.session_state["nx_event_error"] = "Conversation could not be updated."
            elif response.status_code != 200:
                st.session_state["nx_event_error"] = "Unable to complete conversation action."

        except requests.exceptions.Timeout:
            st.session_state["nx_event_error"] = "Request timed out. Check chat history before retrying."
        except requests.exceptions.RequestException:
            st.session_state["nx_event_error"] = "Unable to connect to the backend."
        except (ValueError, KeyError, TypeError):
            st.session_state["nx_event_error"] = "Invalid conversation data or action."

        st.rerun()
        return

    # ==========================================
    # START NEW CHAT
    # ==========================================

    if action == "new_chat":
        if st.session_state.get("nx_stream_ticket"):
            invalidate_history_cache()
        st.session_state["nx_stream_ticket"] = None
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

    messages.append({"role": "user", "content": message})

    try:
        response = send_message(
            message=message,
            access_token=st.session_state["access_token"],
            history=[],
            conversation_id=st.session_state.get("nx_conversation_id")
        )

        if response.status_code == 401:
            logout()
            return

        if response.status_code == 200:
            result = response.json()
            reply = None
            if isinstance(result, dict):
                conversation_id = result.get("conversation_id")
                if type(conversation_id) is int and conversation_id > 0:
                    st.session_state["nx_conversation_id"] = conversation_id
                reply = next(
                    (
                        result[key]
                        for key in ("response", "reply", "answer")
                        if isinstance(result.get(key), str) and result[key].strip()
                    ),
                    None
                )
            if not reply:
                reply = "Unexpected AI response format."
        elif response.status_code == 403:
            reply = "Access denied. Check your account."
        elif response.status_code == 404:
            reply = "Conversation not found. Please start a new chat."
        elif response.status_code == 429:
            reply = "AI usage limit reached. Please try again later."
        elif response.status_code == 502:
            reply = "Gemini AI is temporarily unavailable."
        else:
            reply = "Unable to generate a response."

    except requests.exceptions.Timeout:
        reply = "AI response timed out. Check your chat history before retrying."
    except requests.exceptions.RequestException:
        reply = "Unable to connect to the Nexora AI backend."
    except ValueError:
        reply = "Invalid response received from the backend."

    messages.append({"role": "ai", "content": reply})
    st.session_state["nx_messages"] = messages
    invalidate_history_cache()
    st.rerun()
