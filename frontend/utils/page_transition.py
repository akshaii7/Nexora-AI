import streamlit as st


def inject_page_transition():

    st.markdown("""
<style>

@keyframes nexoraPageEnter {

    from {
        opacity: 0.65;
    }

    to {
        opacity: 1;
    }

}

[data-testid="stMainBlockContainer"] {

    animation: nexoraPageEnter 0.25s ease-out;

}

@media (prefers-reduced-motion: reduce) {

    [data-testid="stMainBlockContainer"] {

        animation: none !important;

    }

}

</style>
    """, unsafe_allow_html=True)