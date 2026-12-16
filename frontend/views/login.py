from time import monotonic
import streamlit as st
import requests

from services.auth_service import login_user
from utils.auth_ui_theme import inject_glass_auth_theme
from utils.session import persist_session


def show_login():

    inject_glass_auth_theme()

    st.markdown(
        """
<div style="text-align:center; margin-bottom:18px;">
<div style="font-size:13px; letter-spacing:0.18em; color:#9d8bff; font-weight:700;">NEXORA AI</div>
<h2 style="color:#ffffff; margin:6px 0 4px; font-weight:600;">Welcome back</h2>
<p style="color:#8a8f9e; font-size:14px;">Sign in to access your AI workspace</p>
</div>
        """,
        unsafe_allow_html=True
    )

    with st.form("login_form"):

        email = st.text_input(
            "Email Address",
            placeholder="you@example.com"
        )

        password = st.text_input(
            "Password",
            type="password",
            placeholder="••••••••"
        )

        submitted = st.form_submit_button("Sign In")

    if submitted:

        if not email or not password:
            st.warning("Please enter both email and password.")
            return

        try:

            with st.spinner("Signing in..."):

                response = login_user(email, password)

                if response is None:
                    st.error("Cannot connect to backend server.")
                    return

                if response.status_code != 200:
                    st.error("Login failed. Check your credentials.")
                    return

                data = response.json()

                access_token = data.get("access_token")
                user = data.get("user")

                if not access_token or not isinstance(user, dict):
                    st.error("Invalid login response.")
                    return

                role = user.get("role")

                if role not in ("USER", "ADMIN"):
                    st.error("Invalid account role.")
                    return

                for _stale_key in (
                    "nx_history_cache",
                    "nx_gw_status_cache",
                    "nx_gw_connect_url_cache",
                    "nx_conversation_id",
                    "nx_messages",
                    "nx_stream_ticket",
                ):
                    st.session_state.pop(_stale_key, None)

                st.session_state["access_token"] = access_token
                st.session_state["authenticated"] = True
                st.session_state["nx_logged_out"] = False
                st.session_state["nx_clear_stored_token"] = False
                st.session_state["user"] = user
                st.session_state["role"] = role
                st.session_state["is_admin"] = (role == "ADMIN")
                st.session_state["auth_view"] = None
                st.session_state["nx_cache_owner"] = access_token
                st.session_state["nx_profile_cache"] = {
                    "data": user,
                    "time": monotonic()
                }

                st.session_state["current_page"] = (
                    "admin" if role == "ADMIN" else "workspace"
                )
                persist_session(access_token, user)

            st.rerun()

        except requests.exceptions.RequestException:
            st.error("Cannot connect to backend server.")

    st.markdown(
        "<div style='height:8px;'></div>",
        unsafe_allow_html=True
    )

    if st.button(
        "Don't have an account? Create one →",
        use_container_width=True
    ):
        st.session_state["auth_view"] = "register"
        st.rerun()

    if st.button(
        "← Back to Nexora AI",
        use_container_width=True
    ):
        st.session_state["auth_view"] = None
        st.rerun()
