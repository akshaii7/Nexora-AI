import streamlit as st


def inject_global_theme():

    st.markdown("""
<style>

    /* GLOBAL BACKGROUND */

    html,
    body,
    #root,
    .stApp {

        background-color: #06070c !important;

    }

    /* HIDE STREAMLIT DEFAULT UI */

    #MainMenu,
    header[data-testid="stHeader"],
    footer[data-testid="stFooter"],
    [data-testid="stToolbar"],
    [data-testid="stDecoration"],
    [data-testid="stStatusWidget"],
    [data-testid="stDeployButton"],
    [data-testid="stSidebar"],
    [data-testid="stSidebarCollapsedControl"],
    [data-testid="stSidebarCollapseButton"] {

        display: none !important;

    }

    /* PREVENT HORIZONTAL OVERFLOW */

    [data-testid="stAppViewContainer"] {

        overflow-x: hidden !important;

    }

    /* REMOVE DEFAULT IFRAME BORDER */

    iframe {

        border: none !important;

    }

    /* SMOOTH BUTTON INTERACTION */

    button {

        transition:
            background-color 0.18s ease,
            border-color 0.18s ease,
            box-shadow 0.18s ease;

    }

    /* SCROLLBAR */

    ::-webkit-scrollbar {

        width: 6px;
        height: 6px;

    }

    ::-webkit-scrollbar-track {

        background: transparent;

    }

    ::-webkit-scrollbar-thumb {

        background: #292c36;
        border-radius: 10px;

    }

    /* REDUCED MOTION */

    @media (prefers-reduced-motion: reduce) {

        *,
        *::before,
        *::after {

            animation: none !important;
            transition: none !important;

        }

    }

</style>
    """, unsafe_allow_html=True)