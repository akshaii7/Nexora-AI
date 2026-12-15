from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.services.google_oauth_service import (
    build_google_consent_url,
    disconnect_google_account,
    exchange_code_and_store,
    get_google_connection_status,
    verify_oauth_state,
)

router = APIRouter(prefix="/integrations", tags=["Integrations"])


@router.get("/google/connect-url")
@router.get("/google/connect")
def google_connect(current_user=Depends(get_current_user)):
    try:
        auth_url = build_google_consent_url(current_user.id)
        return {"auth_url": auth_url}
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/google/callback")
def google_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    error: str = Query(default=""),
    db: Session = Depends(get_db),
):
    frontend_base = settings.FRONTEND_URL.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend_base}?google_oauth=error&reason={error}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_base}?google_oauth=error&reason=missing_params")

    try:
        user_id = verify_oauth_state(state)
        exchange_code_and_store(db, user_id, code)
        return RedirectResponse(url=f"{frontend_base}?google_oauth=connected")
    except Exception:
        return RedirectResponse(url=f"{frontend_base}?google_oauth=error&reason=exchange_failed")


@router.get("/google/status")
def google_status(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_google_connection_status(db, current_user.id)


@router.post("/google/disconnect")
@router.delete("/google/disconnect")
def google_disconnect(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    removed = disconnect_google_account(db, current_user.id)
    return {"disconnected": removed}
