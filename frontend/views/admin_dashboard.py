from pathlib import Path
from uuid import uuid4
from datetime import date

import requests
import streamlit as st
import streamlit.components.v1 as components

from services.admin_service import (
    get_dashboard_stats,
    get_all_users,
    block_user,
    unblock_user,
    delete_user
)

from utils.session import (
    is_admin,
    logout,
    go_to_workspace
)


_dashboard = components.declare_component(
    "nexora_admin_ui",
    path=str(
        Path(__file__).parent / "nexora_admin_ui"
    )
)


# Validate numeric values

def valid_count(value):

    return (
        type(value) is int
        and 0 <= value <= 9007199254740991
    )


# Handle user management actions

def handle_user_action(event, token, users):

    if not is_admin():

        return

    action = event.get("action")

    user_id = event.get("user_id")

    if type(user_id) is not int or user_id <= 0:

        st.error("Invalid user ID.")
        return

    target_user = next(
        (
            user for user in users
            if user["id"] == user_id
        ),
        None
    )

    if target_user is None:

        st.error("User not found.")
        return

    # Protect admin accounts

    if target_user.get("role") != "USER":

        st.error("Protected account cannot be modified.")
        return

    try:

        if action == "block_user":

            response = block_user(token, user_id)

        elif action == "unblock_user":

            response = unblock_user(token, user_id)

        elif action == "delete_user":

            if event.get("confirmed") is not True:

                st.error("Delete confirmation required.")
                return

            response = delete_user(token, user_id)

        else:

            return

    except requests.exceptions.RequestException:

        st.error("Unable to connect to backend server.")
        return

    # Expired token

    if response.status_code == 401:

        logout()
        return

    # Read API response

    try:

        result = response.json()

        if not isinstance(result, dict):

            result = {}

    except ValueError:

        result = {}

    if response.status_code == 200:

        st.session_state["nx_admin_notice"] = {
            "type": "success",
            "message": str(
                result.get("message")
                or "Action completed successfully."
            )
        }

        st.rerun()

    else:

        detail = result.get("detail")

        if not isinstance(detail, str):

            detail = "Unable to complete user action."

        st.session_state["nx_admin_notice"] = {
            "type": "error",
            "message": detail
        }

        st.rerun()


# Admin Dashboard

def show_admin_dashboard():

    # Admin access protection

    if not is_admin():

        st.error("Access denied.")
        return

    token = st.session_state.get("access_token")

    if not token:

        logout()
        return

    # Dashboard statistics

    try:

        response = get_dashboard_stats(token)

    except requests.exceptions.RequestException:

        st.error("Cannot connect to backend server.")
        return

    if response.status_code in (401, 403):

        logout()
        return

    if response.status_code != 200:

        st.error("Unable to load admin dashboard.")
        return

    try:

        admin = response.json()

    except ValueError:

        st.error("Invalid dashboard response.")
        return

    if not isinstance(admin, dict):

        st.error("Invalid dashboard data.")
        return

    # Dashboard metrics

    fields = (
        "total_users",
        "active_users",
        "blocked_users",
        "api_requests",
        "total_conversations",
        "input_tokens",
        "output_tokens",
        "api_errors",
        "agent_runs",
        "agent_successes",
        "agent_failures",
        "tool_calls",
        "voice_sessions",
        "voice_errors"
    )

    source = admin.get("metrics")

    if not isinstance(source, dict):

        source = {}

    metrics = {}

    for key in fields:

        value = source.get(
            key,
            admin.get(key)
        )

        if valid_count(value):

            metrics[key] = value

    # Registered users

    users = []

    users_total = None

    users_error = None

    offset = 0

    limit = 100

    try:

        users_response = get_all_users(
            token,
            offset=offset,
            limit=limit
        )

        if users_response.status_code in (401, 403):

            logout()
            return

        elif users_response.status_code == 200:

            users_data = users_response.json()

            if not isinstance(users_data, dict):

                users_error = "Invalid users response."

            else:

                raw_users = users_data.get("users")

                total = users_data.get("total")

                if (
                    isinstance(raw_users, list)
                    and valid_count(total)
                ):

                    users_total = total

                    for user in raw_users:

                        if not isinstance(user, dict):

                            continue

                        if not valid_count(user.get("id")):

                            continue

                        if type(user.get("is_active")) is not bool:

                            continue

                        users.append({

                            "id": user["id"],

                            "name": str(
                                user.get("name") or ""
                            ),

                            "email": str(
                                user.get("email") or ""
                            ),

                            "role": str(
                                user.get("role") or ""
                            ),

                            "is_active": user["is_active"],

                            "created_at": str(
                                user.get("created_at") or ""
                            )

                        })

                else:

                    users_error = "Invalid users data."

        else:

            users_error = "Unable to load registered users."

    except requests.exceptions.RequestException:

        users_error = "Cannot connect to users API."

    except ValueError:

        users_error = "Invalid users response."

    # API usage history

    history = []

    raw = admin.get("usage_history")

    if isinstance(raw, list):

        for item in raw[-366:]:

            if not isinstance(item, dict):

                continue

            try:

                day = date.fromisoformat(
                    str(item.get("date"))
                ).isoformat()

            except ValueError:

                continue

            count = item.get("requests")

            if valid_count(count):

                history.append({

                    "date": day,

                    "requests": count

                })

    # Dashboard layout

    st.markdown(
        """
<style>

.stApp {
    background: #000000 !important;
}

[data-testid="stHeader"],
[data-testid="stToolbar"],
[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stSidebarCollapseButton"] {

    display: none !important;

}

[data-testid="stAppViewBlockContainer"],
[data-testid="stMainBlockContainer"],
[data-testid="stVerticalBlock"],
.main .block-container {
    max-width: 100% !important;
    padding-top: 0 !important;
    padding-bottom: 0 !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
    margin-top: 0 !important;
}

iframe[title*="nexora_admin_ui"] {

    border: 0 !important;

}


iframe[title*="nexora_admin_ui"] {
    border: 0 !important;
    margin-top: 0 !important;
    display: block !important;
}
[data-testid="stIFrame"] {
    margin-top: 0 !important;
    padding-top: 0 !important;
}
header[data-testid="stHeader"],
div[data-testid="stToolbar"],
div[data-testid="stDecoration"],
div[data-testid="stStatusWidget"],
#MainMenu {
    display: none !important;
    height: 0 !important;
    visibility: hidden !important;
}
.stApp,
[data-testid="stAppViewContainer"],
section.main,
section.main > div.block-container,
.block-container {
    padding-top: 0 !important;
    padding-bottom: 0 !important;
    padding-left: 0 !important;
    padding-right: 0 !important;
    margin-top: 0 !important;
    max-width: 100% !important;
    background-color: #070709 !important;
}
div[data-testid="stIFrame"],
div[data-testid="stIFrame"] > iframe,
iframe[title*="nexora_admin_ui"] {
    width: 100% !important;
    min-height: 100vh !important;
    height: 100vh !important;
    margin-top: 0 !important;
    padding-top: 0 !important;
    border: none !important;
    display: block !important;
    background-color: #070709 !important;
}
/* NEXORA_ADMIN_TOP_GAP_LOCK_V2 */
header[data-testid="stHeader"],
div[data-testid="stToolbar"],
div[data-testid="stDecoration"],
div[data-testid="stStatusWidget"],
[data-testid="stAppHeader"],
#MainMenu {
    display: none !important;
    height: 0 !important;
    min-height: 0 !important;
    visibility: hidden !important;
}
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stAppViewContainer"] > section,
section.main,
section.main > div,
section.main > div.block-container,
.block-container,
[data-testid="stVerticalBlock"],
[data-testid="stVerticalBlockBorderWrapper"],
[data-testid="stElementContainer"] {
    padding-top: 0 !important;
    margin-top: 0 !important;
    gap: 0 !important;
    max-width: 100% !important;
}
div[data-testid="stIFrame"],
div[data-testid="stIFrame"] > iframe,
iframe[title*="nexora_admin_ui"],
iframe {
    margin-top: 0 !important;
    padding-top: 0 !important;
    top: 0 !important;
    position: relative !important;
    display: block !important;
    width: 100% !important;
    height: 100vh !important;
    min-height: 100vh !important;
    border: none !important;
}
</style>
        """,
        unsafe_allow_html=True
    )

    # Action notification

    notice = st.session_state.pop(
        "nx_admin_notice",
        None
    )

    if isinstance(notice, dict):

        message = notice.get("message", "")

        if notice.get("type") == "success":

            st.toast(message, icon="✅")

        else:

            st.error(message)

    # Unique component session

    if "nx_admin_component_key" not in st.session_state:

        st.session_state["nx_admin_component_key"] = (
            uuid4().hex
        )

    # Render HTML dashboard

    event = _dashboard(

        data={

            "name": str(
                admin.get("name") or "Administrator"
            ),

            "email": str(
                admin.get("email") or ""
            ),

            "metrics": metrics,

            "usage_history": history,

            "users": users,

            "users_total": users_total,

            "users_offset": offset,

            "users_limit": limit,

            "users_error": users_error,

            "management_enabled": True

        },

        key=st.session_state["nx_admin_component_key"],

        default=None

    )

    # Handle JavaScript events

    if not isinstance(event, dict):

        return

    action = event.get("action")

    # Back to Chat

    if action == "back_to_chat":

        st.session_state.pop(
            "nx_admin_component_key",
            None
        )

        go_to_workspace()
        return

    # Logout

    elif action == "logout":

        logout()
        return

    # User management

    elif action in (
        "block_user",
        "unblock_user",
        "delete_user",
        "refresh_users"
    ):

        # Prevent repeated execution during reruns

        event_id = event.get("event_id")

        if not isinstance(event_id, str):

            return

        if not event_id or len(event_id) > 128:

            return

        processed = st.session_state.setdefault(
            "nx_processed_admin_events",
            []
        )

        if event_id in processed:

            return

        processed.append(event_id)

        st.session_state["nx_processed_admin_events"] = (
            processed[-100:]
        )

        # Refresh user directory

        if action == "refresh_users":

            st.rerun()

        # Block / Unblock / Delete

        else:

            handle_user_action(
                event,
                token,
                users
            )
