import time
import requests
import streamlit as st
from services.auth_service import login_user, register_user
from utils.auth_ui_theme import inject_glass_auth_theme
from views.login import establish_auth_session


def _extract_register_error(response) -> tuple[str, int | None]:
    try:
        body = response.json()
        detail = body.get("detail")
        if isinstance(detail, dict):
            msg = str(detail.get("message") or "Registration failed. Please try again.")
            return msg, detail.get("cooldown_remaining")
        if isinstance(detail, str) and detail.strip():
            return detail.strip(), None
        if isinstance(detail, list) and detail:
            first = detail[0]
            if isinstance(first, dict) and first.get("msg"):
                return str(first["msg"]), None
    except Exception:
        pass
    return "Registration failed. Please try again.", None


def _go_to_otp_page(email: str, verification_token: str, cooldown_seconds: int, info_message: str):
    st.session_state["pending_verify_email"] = email.strip().lower()
    st.session_state["pending_verify_token"] = verification_token
    st.session_state["otp_cooldown_until"] = time.time() + max(0, int(cooldown_seconds))
    st.session_state["otp_error_message"] = ""
    st.session_state["otp_success_message"] = ""
    st.session_state["otp_info_message"] = info_message
    st.session_state["otp_clear_inputs"] = True
    st.session_state["auth_view"] = "verify_otp"
    st.rerun()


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
        password = st.text_input("Password", type="password", placeholder="Minimum 8 characters")
        submitted = st.form_submit_button("Create Account")

    if submitted:
        if not name or not email or not password:
            st.warning("Please fill in all fields.")
            return

        if st.session_state.get("_nx_register_inflight"):
            return

        normalized_email = email.strip().lower()
        st.session_state["_nx_register_inflight"] = True
        try:
            with st.spinner("Creating your account..."):
                response = register_user(name, normalized_email, password)
        except requests.exceptions.Timeout:
            st.error("The server is waking up and took too long to respond. If you received a verification code in your email, click Sign In to enter it, or try again.")
            return
        except requests.exceptions.RequestException:
            st.error("Cannot connect to backend server. Please try again.")
            return
        finally:
            st.session_state["_nx_register_inflight"] = False

        if response is None:
            st.error("Cannot connect to backend server.")
        elif response.status_code in (200, 201):
            data = response.json()
            if data.get("requires_verification"):
                _go_to_otp_page(
                    email=data.get("email") or normalized_email,
                    verification_token=data.get("verification_token") or "",
                    cooldown_seconds=int(data.get("cooldown_seconds") or 60),
                    info_message=data.get("message") or "A 6-digit verification code has been sent to your email.",
                )
            err = establish_auth_session(data)
            if err:
                st.error(err)
                return
            st.rerun()
        elif response.status_code == 429:
            msg, cooldown_rem = _extract_register_error(response)
            # If this session already has a valid verification token for this email (e.g. double submit), open OTP page directly
            if (
                st.session_state.get("pending_verify_email") == normalized_email
                and st.session_state.get("pending_verify_token")
            ):
                _go_to_otp_page(
                    email=normalized_email,
                    verification_token=st.session_state["pending_verify_token"],
                    cooldown_seconds=int(cooldown_rem or 0),
                    info_message="A verification code was already sent to your email. Please enter it below.",
                )
            # Otherwise, safely authenticate with the submitted password to obtain a valid
            # verification_token for the pending account (never weakens verification_token checks).
            if cooldown_rem is not None:
                try:
                    with st.spinner("Checking your pending verification..."):
                        login_resp = login_user(normalized_email, password)
                    if login_resp is not None and login_resp.status_code == 403:
                        det = login_resp.json().get("detail")
                        if (
                            isinstance(det, dict)
                            and det.get("code") == "EMAIL_NOT_VERIFIED"
                            and det.get("verification_token")
                        ):
                            _go_to_otp_page(
                                email=det.get("email") or normalized_email,
                                verification_token=det["verification_token"],
                                cooldown_seconds=int(det.get("cooldown_remaining") or cooldown_rem or 0),
                                info_message="A verification code was already sent to your email. Please enter it below.",
                            )
                except requests.exceptions.RequestException:
                    pass
                st.warning(f"{msg} If you already received a verification code, sign in with your email and password to enter it.")
            else:
                st.error(msg)
        else:
            msg, _ = _extract_register_error(response)
            st.error(msg)

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    if st.button("Already have an account? Sign in →", use_container_width=True):
        st.session_state["auth_view"] = "login"
        st.rerun()

    if st.button("← Back to Nexora AI", use_container_width=True):
        st.session_state["auth_view"] = None
        st.rerun()