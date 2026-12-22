from pathlib import Path
import time
import requests
import streamlit as st
import streamlit.components.v1 as components

from services.auth_service import resend_email_otp, verify_email_otp
from utils.auth_ui_theme import inject_glass_auth_theme
from views.login import establish_auth_session

_OTP_COMPONENT_DIR = Path(__file__).resolve().parent / "nexora_otp_ui"
_otp_widget = components.declare_component("nexora_otp_ui", path=str(_OTP_COMPONENT_DIR))


def _extract_error_detail(response) -> tuple[str, int | None]:
    try:
        body = response.json()
        detail = body.get("detail")
        if isinstance(detail, dict):
            return str(detail.get("message") or "Request failed."), detail.get("cooldown_remaining")
        if isinstance(detail, str):
            return detail, None
    except Exception:
        pass
    return "Verification failed. Please try again.", None


def show_verify_otp():
    inject_glass_auth_theme()

    email = (st.session_state.get("pending_verify_email") or "").strip()
    verification_token = (st.session_state.get("pending_verify_token") or "").strip()
    if not email or not verification_token:
        st.session_state["auth_view"] = "login"
        st.rerun()
        return

    st.markdown(
        """
        <div style="text-align:center; margin-bottom: 16px;">
            <div style="font-size:13px; letter-spacing:0.18em; color:#9d8bff; font-weight:700;">NEXORA AI</div>
            <h2 style="color:#ffffff; margin:6px 0 4px; font-weight:600;">Verify your email</h2>
            <p style="color:#8a8f9e; font-size:14px;">Enter the 6-digit code we sent to your inbox</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cooldown_until = float(st.session_state.get("otp_cooldown_until") or 0.0)
    cooldown_remaining = max(0, int(round(cooldown_until - time.time())))

    event = _otp_widget(
        email=email,
        cooldown_remaining=cooldown_remaining,
        cooldown_key=int(round(cooldown_until)),
        last_handled_event_id=st.session_state.get("_nx_last_otp_event_id") or "",
        error_message=st.session_state.get("otp_error_message") or "",
        success_message=st.session_state.get("otp_success_message") or "",
        info_message=st.session_state.get("otp_info_message") or "",
        clear_inputs=bool(st.session_state.pop("otp_clear_inputs", False)),
        key="nexora_otp_verify_widget",
    )

    if isinstance(event, dict):
        event_id = event.get("event_id")
        if event_id and event_id != st.session_state.get("_nx_last_otp_event_id"):
            st.session_state["_nx_last_otp_event_id"] = event_id
            action = event.get("action")

            if action == "verify":
                otp_code = (event.get("otp") or "").strip()
                st.session_state["otp_error_message"] = ""
                st.session_state["otp_success_message"] = ""
                st.session_state["otp_info_message"] = ""
                try:
                    resp = verify_email_otp(email, otp_code, verification_token)
                    if resp is None:
                        st.session_state["otp_error_message"] = "Cannot connect to backend server."
                    elif resp.status_code == 200:
                        err = establish_auth_session(resp.json())
                        if err:
                            st.session_state["otp_error_message"] = err
                        else:
                            for k in (
                                "pending_verify_email",
                                "pending_verify_token",
                                "otp_cooldown_until",
                                "otp_error_message",
                                "otp_success_message",
                                "otp_info_message",
                                "_nx_last_otp_event_id",
                            ):
                                st.session_state.pop(k, None)
                            st.rerun()
                    else:
                        msg, _ = _extract_error_detail(resp)
                        st.session_state["otp_error_message"] = msg
                except requests.exceptions.RequestException:
                    st.session_state["otp_error_message"] = "Cannot connect to backend server."
                st.rerun()

            elif action == "resend":
                st.session_state["otp_error_message"] = ""
                st.session_state["otp_success_message"] = ""
                st.session_state["otp_info_message"] = ""
                try:
                    resp = resend_email_otp(email, verification_token)
                    if resp is None:
                        st.session_state["otp_error_message"] = "Cannot connect to backend server."
                    elif resp.status_code == 200:
                        body = resp.json()
                        cd = int(body.get("cooldown_seconds") or 60)
                        st.session_state["otp_cooldown_until"] = time.time() + cd
                        st.session_state["otp_success_message"] = body.get("message") or "A new verification code has been sent."
                        st.session_state["otp_clear_inputs"] = True
                    else:
                        msg, rem = _extract_error_detail(resp)
                        if rem is not None:
                            st.session_state["otp_cooldown_until"] = time.time() + int(rem)
                        st.session_state["otp_error_message"] = msg
                except requests.exceptions.RequestException:
                    st.session_state["otp_error_message"] = "Cannot connect to backend server."
                st.rerun()

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    if st.button("← Back to Sign In", use_container_width=True):
        for k in ("otp_error_message", "otp_success_message", "otp_info_message"):
            st.session_state.pop(k, None)
        st.session_state["auth_view"] = "login"
        st.rerun()
