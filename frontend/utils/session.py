from time import monotonic
import json
import streamlit as st
from streamlit_cookies_controller import CookieController
from services.auth_service import get_current_user


COOKIE_MAX_AGE_SECONDS = 43200 * 60  # 30 days


def _get_cookie_controller():
    return CookieController(key="nx_auth_cookies")


def persist_session(token: str, user_data: dict):
    """Persist JWT access token and basic session details in browser cookies (30 days)."""
    controller = _get_cookie_controller()
    st.session_state["nx_logged_out"] = False
    st.session_state["_nx_last_cookie_token"] = token
    meta = json.dumps({
        "id": user_data.get("id"),
        "name": user_data.get("name", "User"),
        "email": user_data.get("email", ""),
        "role": user_data.get("role", "USER"),
    })
    try:
        controller.set("nx_access_token", token, max_age=COOKIE_MAX_AGE_SECONDS, same_site="lax")
        controller.set("nx_user_meta", meta, max_age=COOKIE_MAX_AGE_SECONDS, same_site="lax")
    except Exception:
        pass


def _safe_cookie_get(controller, name: str):
    try:
        ctx_cookies = getattr(getattr(st, "context", None), "cookies", None)
        if ctx_cookies is not None:
            val = ctx_cookies.get(name)
            if val:
                return val
    except Exception:
        pass
    try:
        return controller.get(name)
    except (TypeError, AttributeError):
        return None


def _load_saved_accounts(controller) -> list[dict]:
    raw = _safe_cookie_get(controller, "nx_saved_accounts")
    if isinstance(raw, list):
        return [a for a in raw if isinstance(a, dict) and a.get("token")]
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [a for a in parsed if isinstance(a, dict) and a.get("token")]
        except Exception:
            pass
    return []


def _persist_saved_accounts(controller, accounts: list[dict]):
    compact = [
        {
            "id": acc.get("id"),
            "name": acc.get("name", "User"),
            "email": acc.get("email", ""),
            "role": acc.get("role", "USER"),
            "token": acc.get("token")
        }
        for acc in accounts[:5]
    ]
    st.session_state["nx_saved_accounts"] = compact
    serialized = json.dumps(compact)
    if st.session_state.get("_nx_last_cookie_accounts") != serialized:
        st.session_state["_nx_last_cookie_accounts"] = serialized
        try:
            controller.set("nx_saved_accounts", serialized)
        except Exception:
            pass


def upsert_saved_account(user_data: dict, token: str):
    controller = _get_cookie_controller()
    accounts = st.session_state.get("nx_saved_accounts") or _load_saved_accounts(controller)
    email = (user_data.get("email") or "").lower()
    updated = []
    found = False
    for acc in accounts:
        if (acc.get("email") or "").lower() == email:
            updated.append({
                "id": user_data.get("id"),
                "name": user_data.get("name", "User"),
                "email": user_data.get("email", ""),
                "role": user_data.get("role", "USER"),
                "token": token
            })
            found = True
        else:
            updated.append(acc)
    if not found:
        updated.insert(0, {
            "id": user_data.get("id"),
            "name": user_data.get("name", "User"),
            "email": user_data.get("email", ""),
            "role": user_data.get("role", "USER"),
            "token": token
        })
    _persist_saved_accounts(controller, updated)


def switch_account(target_email: str):
    controller = _get_cookie_controller()
    accounts = st.session_state.get("nx_saved_accounts") or _load_saved_accounts(controller)
    target = next(
        (a for a in accounts if (a.get("email") or "").lower() == target_email.lower()),
        None
    )
    if not target:
        return False

    token = target.get("token")
    try:
        resp = get_current_user(token)
        if resp.status_code == 200:
            user_data = resp.json()
            st.session_state["authenticated"] = True
            st.session_state["access_token"] = token
            st.session_state["user"] = user_data
            st.session_state["role"] = user_data.get("role", "USER")
            st.session_state["auth_view"] = None
            st.session_state["nx_profile_cache"] = {"data": user_data, "time": monotonic()}
            st.session_state.pop("nx_history_cache", None)
            st.session_state["nx_switching_account"] = True
            st.session_state["_nx_last_cookie_token"] = token
            try:
                controller.set("nx_access_token", token)
            except Exception:
                pass
            upsert_saved_account(user_data, token)
            st.rerun()
            return True
        else:
            remaining = [a for a in accounts if (a.get("email") or "").lower() != target_email.lower()]
            _persist_saved_accounts(controller, remaining)
            st.session_state["auth_view"] = "login"
            st.session_state["authenticated"] = False
            st.session_state["access_token"] = None
            st.rerun()
    except Exception:
        pass
    return False


def start_add_account():
    controller = _get_cookie_controller()
    st.session_state["_nx_last_cookie_token"] = None
    try:
        controller.remove("nx_access_token")
    except Exception:
        pass
    st.session_state["authenticated"] = False
    st.session_state["access_token"] = None
    st.session_state["user"] = None
    st.session_state["role"] = None
    st.session_state["auth_view"] = "login"
    st.rerun()


def initialize_session():
    defaults = {
        "authenticated": False,
        "access_token": None,
        "user": None,
        "role": None,
        "auth_view": None,
        "current_page": None,
        "nx_saved_accounts": []
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    controller = _get_cookie_controller()

    if not st.session_state["nx_saved_accounts"]:
        st.session_state["nx_saved_accounts"] = _load_saved_accounts(controller)

    current_token = st.session_state.get("access_token")

    # Sync token to cookie only once when changed (prevents rerun loops)
    if st.session_state.get("authenticated") and current_token:
        st.session_state["nx_logged_out"] = False
        if st.session_state.get("_nx_last_cookie_token") != current_token:
            persist_session(current_token, st.session_state.get("user") or {})
        return

    # Restore session from cookie on fresh page reload (never when explicitly logged out)
    if (
        not st.session_state.get("nx_logged_out")
        and not st.session_state.get("authenticated")
        and not st.session_state.get("_nx_cookie_checked")
    ):
        cookie_token = _safe_cookie_get(controller, "nx_access_token")
        if cookie_token:
            st.session_state["_nx_cookie_checked"] = True
            try:
                resp = get_current_user(cookie_token)
                if resp.status_code == 200:
                    user_data = resp.json()
                    st.session_state["authenticated"] = True
                    st.session_state["nx_logged_out"] = False
                    st.session_state["access_token"] = cookie_token
                    st.session_state["_nx_last_cookie_token"] = cookie_token
                    st.session_state["user"] = user_data
                    st.session_state["role"] = user_data.get("role", "USER")
                    st.session_state["is_admin"] = (user_data.get("role") == "ADMIN")
                    st.session_state["auth_view"] = None
                    st.session_state["nx_profile_cache"] = {
                        "data": user_data,
                        "time": monotonic(),
                    }
                    st.session_state["current_page"] = (
                        "admin" if user_data.get("role") == "ADMIN" else "workspace"
                    )
                elif resp.status_code in (401, 403):
                    st.session_state["nx_clear_stored_token"] = True
                    try:
                        controller.remove("nx_access_token")
                        controller.remove("nx_user_meta")
                    except Exception:
                        pass
            except Exception:
                pass


def is_authenticated() -> bool:
    return bool(
        st.session_state.get("authenticated")
        and st.session_state.get("access_token")
    )


def is_admin() -> bool:
    return is_authenticated() and st.session_state.get("role") == "ADMIN"


def go_to_admin():
    st.session_state["current_page"] = "admin"
    st.rerun()


def clear_session():
    """Clear all stored auth cookies, tokens, and session state keys."""
    controller = _get_cookie_controller()
    user = st.session_state.get("user") or {}
    current_email = (user.get("email") or "").lower()
    accounts = st.session_state.get("nx_saved_accounts") or _load_saved_accounts(controller)
    remaining = [a for a in accounts if (a.get("email") or "").lower() != current_email]
    _persist_saved_accounts(controller, remaining)

    try:
        if _safe_cookie_get(controller, "nx_access_token"):
            controller.remove("nx_access_token")
        if _safe_cookie_get(controller, "nx_user_meta"):
            controller.remove("nx_user_meta")
    except Exception:
        pass

    st.session_state.clear()
    st.session_state["nx_logged_out"] = True
    st.session_state["nx_clear_stored_token"] = True
    st.session_state["_nx_cookie_checked"] = True
    st.session_state["authenticated"] = False
    st.session_state["access_token"] = None
    st.session_state["user"] = None
    st.session_state["role"] = None
    st.session_state["is_admin"] = False
    st.session_state["nx_cache_owner"] = None
    st.session_state["current_page"] = "workspace"


def logout():
    clear_session()
    st.rerun()


def go_to_workspace():
    st.session_state["_nx_cookie_checked"] = True
    st.session_state["auth_view"] = None
    if st.session_state.get("current_page") != "workspace":
        st.session_state["current_page"] = "workspace"
        st.rerun()
