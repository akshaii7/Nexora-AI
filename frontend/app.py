import streamlit as st

from utils.global_theme import inject_global_theme

from views.login import show_login
from views.register import show_register
from views.workspace import show_workspace
from views.admin_dashboard import show_admin_dashboard

from utils.session import (
    initialize_session,
    is_authenticated,
    is_admin,
    go_to_admin,
    logout
)


# PAGE CONFIGURATION

st.set_page_config(
    page_title="Nexora AI",
    page_icon="🌌",
    layout="wide",
    initial_sidebar_state="collapsed"
)


# GLOBAL UI THEME

inject_global_theme()


# INITIALIZE SESSION

initialize_session()


# PAGE ROUTER

def render_page():

    # AUTHENTICATED USERS

    if is_authenticated():

        st.session_state["auth_view"] = None

        # ADMIN ACCOUNT

        if is_admin():

            current_page = st.session_state.get(
                "current_page"
            )

            # ADMIN CHAT WORKSPACE

            if current_page == "workspace":

                if st.button(
                    "Open Admin Dashboard",
                    key="open_admin_dashboard"
                ):

                    go_to_admin()

                show_workspace()

            # ADMIN DASHBOARD

            else:

                show_admin_dashboard()

        # NORMAL USER

        elif st.session_state.get("role") == "USER":

            show_workspace()

        # INVALID ACCOUNT ROLE

        else:

            logout()

        return

    # LOGIN PAGE

    auth_view = st.session_state.get("auth_view")

    if auth_view == "login":

        show_login()

    # REGISTER PAGE

    elif auth_view == "register":

        show_register()

    # PUBLIC LANDING PAGE

    else:

        show_workspace()


# RENDER CURRENT PAGE

render_page()