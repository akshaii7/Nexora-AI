import streamlit as st


def initialize_session():

    defaults = {
        "authenticated": False,
        "access_token": None,
        "user": None,
        "role": None,
        "auth_view": None,
        "current_page": None
    }

    for key, value in defaults.items():

        if key not in st.session_state:
            st.session_state[key] = value


def is_authenticated():

    return bool(
        st.session_state.get("authenticated")
        and st.session_state.get("access_token")
    )


def is_admin():

    return bool(
        is_authenticated()
        and st.session_state.get("role") == "ADMIN"
    )


def go_to_workspace():

    if is_authenticated():

        st.session_state["current_page"] = "workspace"

        st.rerun()


def go_to_admin():

    if is_admin():

        st.session_state["current_page"] = "admin"

        st.rerun()


def logout():

    st.session_state.clear()

    st.rerun()