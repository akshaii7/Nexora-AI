import time
import streamlit as st
from services.auth_service import register_user
from utils.auth_ui_theme import inject_glass_auth_theme
from views.login import establish_auth_session


def show_register():
    inject_glass_auth_theme()

    st.markdown("""
    <div style="text-align:center; margin-bottom: 18px;">
        <div style="font-size:13px; letter-spacing:0.18em; color:#9d8bff; font-weight:700;">NEXORA AI</div>
        <h2 style="color:#ffffff; margin:6px 0 4px; font-weight:600;">Create your account</h2>
        <p style="color:#8a8f9e; font-size:14px;">Join Nexora AI intelligent workspace</p>
    </div>
    """, unsafe_allow_html=True)

    with st.form("register_form"):
        name = st.text_input("Full Name", placeholder="Akshai")
        email = st.text_input("Email Address", placeholder="you@example.com")
        password = st.text_input("Password", type="password", placeholder="Minimum 6 characters")
        submitted = st.form_submit_button("Create Account")

    if submitted:
        if not name or not email or not password:
            st.warning("Please fill in all fields.")
            return

        response = register_user(name, email, password)
        if response is None:
            st.error("Cannot connect to backend server.")
        elif response.status_code in (200, 201):
            data = response.json()
            if data.get("requires_verification"):
                st.session_state["pending_verify_email"] = data.get("email") or email.strip().lower()
                st.session_state["pending_verify_token"] = data.get("verification_token") or ""
                cooldown = int(data.get("cooldown_seconds") or 60)
                st.session_state["otp_cooldown_until"] = time.time() + cooldown
                st.session_state["otp_error_message"] = ""
                st.session_state["otp_success_message"] = ""
                st.session_state["otp_info_message"] = data.get("message") or "A 6-digit verification code has been sent to your email."
                st.session_state["otp_clear_inputs"] = True
                st.session_state["auth_view"] = "verify_otp"
                st.rerun()
            err = establish_auth_session(data)
            if err:
                st.error(err)
                return
            st.rerun()
        else:
            st.error(f"Registration failed: {response.text}")

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    if st.button("Already have an account? Sign in →", use_container_width=True):
        st.session_state["auth_view"] = "login"
        st.rerun()

    if st.button("← Back to Nexora AI", use_container_width=True):
        st.session_state["auth_view"] = None
        st.rerun()