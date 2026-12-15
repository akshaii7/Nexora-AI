import base64
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from typing import Optional
from zoneinfo import ZoneInfo

from googleapiclient.discovery import build

from app.db.session import SessionLocal
from app.services.google_oauth_service import get_user_google_credentials

IST = ZoneInfo("Asia/Kolkata")


def _get_creds_for_user(user_id: int):
    db = SessionLocal()
    try:
        return get_user_google_credentials(db, user_id)
    finally:
        db.close()


def _not_connected_payload(service_name: str) -> dict:
    return {
        "ok": False,
        "error": "google_not_connected",
        "message": f"Google Workspace is not connected for your account. Please connect Google Workspace from the sidebar Plugins menu to use {service_name}.",
    }


# ==========================================
# 1. GMAIL ACTIONS
# ==========================================

def gmail_search_messages(user_id: int, query: str = "", max_results: int = 5) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Gmail")

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    res = service.users().messages().list(
        userId="me",
        q=query or None,
        maxResults=min(max(1, max_results), 10),
    ).execute()

    messages = res.get("messages", [])
    items = []
    for msg in messages:
        detail = service.users().messages().get(
            userId="me",
            id=msg["id"],
            format="metadata",
            metadataHeaders=["From", "Subject", "Date"],
        ).execute()
        headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
        items.append({
            "id": msg["id"],
            "thread_id": detail.get("threadId"),
            "from": headers.get("From", ""),
            "subject": headers.get("Subject", "(No Subject)"),
            "date": headers.get("Date", ""),
            "snippet": detail.get("snippet", ""),
        })

    return {"ok": True, "count": len(items), "emails": items}


def gmail_get_thread_text(user_id: int, thread_id: str) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Gmail")

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    thread = service.users().threads().get(userId="me", id=thread_id, format="full").execute()
    parts_out = []

    def _extract_plain(payload: dict) -> str:
        if payload.get("mimeType") == "text/plain" and payload.get("body", {}).get("data"):
            raw = payload["body"]["data"]
            return base64.urlsafe_b64decode(raw.encode()).decode("utf-8", errors="ignore")
        for part in payload.get("parts", []) or []:
            text = _extract_plain(part)
            if text:
                return text
        return ""

    for m in thread.get("messages", []):
        headers = {h["name"]: h["value"] for h in m.get("payload", {}).get("headers", [])}
        body = _extract_plain(m.get("payload", {})) or m.get("snippet", "")
        parts_out.append({
            "from": headers.get("From", ""),
            "date": headers.get("Date", ""),
            "subject": headers.get("Subject", ""),
            "body": body[:3000],
        })

    return {"ok": True, "thread_id": thread_id, "messages": parts_out}


def gmail_create_draft(user_id: int, to: str, subject: str, body: str) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Gmail")

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    mime_msg = MIMEText(body)
    mime_msg["to"] = to
    mime_msg["subject"] = subject
    raw_msg = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode()

    draft = service.users().drafts().create(
        userId="me",
        body={"message": {"raw": raw_msg}},
    ).execute()

    return {
        "ok": True,
        "draft_id": draft.get("id"),
        "to": to,
        "subject": subject,
        "message": "Draft created in Gmail.",
    }


def gmail_send_reply(user_id: int, to: str, subject: str, body: str, thread_id: Optional[str] = None) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Gmail")

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    mime_msg = MIMEText(body)
    mime_msg["to"] = to
    mime_msg["subject"] = subject
    raw_msg = base64.urlsafe_b64encode(mime_msg.as_bytes()).decode()

    payload = {"raw": raw_msg}
    if thread_id:
        payload["threadId"] = thread_id

    sent = service.users().messages().send(userId="me", body=payload).execute()
    return {
        "ok": True,
        "message_id": sent.get("id"),
        "thread_id": sent.get("threadId"),
        "to": to,
        "subject": subject,
    }


# ==========================================
# 2. GOOGLE CALENDAR ACTIONS
# ==========================================

def calendar_list_events(user_id: int, days_ahead: int = 7, max_results: int = 10) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Google Calendar")

    service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    now_ist = datetime.now(IST)
    end_ist = now_ist + timedelta(days=max(1, min(days_ahead, 30)))

    events_res = service.events().list(
        calendarId="primary",
        timeMin=now_ist.isoformat(),
        timeMax=end_ist.isoformat(),
        maxResults=min(max(1, max_results), 20),
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    events = []
    for ev in events_res.get("items", []):
        start = ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date")
        end = ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date")
        events.append({
            "id": ev.get("id"),
            "summary": ev.get("summary", "(Untitled Event)"),
            "start": start,
            "end": end,
            "location": ev.get("location", ""),
            "html_link": ev.get("htmlLink", ""),
        })

    return {"ok": True, "count": len(events), "events": events}


def calendar_create_event(
    user_id: int,
    summary: str,
    start_iso: str,
    end_iso: str,
    description: str = "",
    attendees: Optional[list[str]] = None,
) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Google Calendar")

    service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    event_body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_iso, "timeZone": "Asia/Kolkata"},
        "end": {"dateTime": end_iso, "timeZone": "Asia/Kolkata"},
    }
    if attendees:
        event_body["attendees"] = [{"email": email.strip()} for email in attendees if email.strip()]

    created = service.events().insert(calendarId="primary", body=event_body).execute()
    return {
        "ok": True,
        "event_id": created.get("id"),
        "summary": created.get("summary"),
        "start": created.get("start", {}).get("dateTime"),
        "end": created.get("end", {}).get("dateTime"),
        "html_link": created.get("htmlLink", ""),
    }


# ==========================================
# 3. GOOGLE DRIVE ACTIONS
# ==========================================

def drive_search_files(user_id: int, query: str, max_results: int = 5) -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Google Drive")

    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    safe_q = query.replace("'", "\'")
    drive_q = f"name contains '{safe_q}' and trashed = false" if safe_q else "trashed = false"

    res = service.files().list(
        q=drive_q,
        pageSize=min(max(1, max_results), 10),
        fields="files(id, name, mimeType, modifiedTime, webViewLink)",
    ).execute()

    return {"ok": True, "files": res.get("files", [])}


def drive_read_document(user_id: int, file_id: str, mime_type: str = "") -> dict:
    creds = _get_creds_for_user(user_id)
    if not creds:
        return _not_connected_payload("Google Drive")

    service = build("drive", "v3", credentials=creds, cache_discovery=False)
    if not mime_type:
        meta = service.files().get(fileId=file_id, fields="id, name, mimeType").execute()
        mime_type = meta.get("mimeType", "")

    if mime_type == "application/vnd.google-apps.document":
        raw = service.files().export(fileId=file_id, mimeType="text/plain").execute()
        text = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else str(raw)
        return {"ok": True, "file_id": file_id, "content": text[:6000]}

    if mime_type.startswith("text/"):
        raw = service.files().get_media(fileId=file_id).execute()
        text = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else str(raw)
        return {"ok": True, "file_id": file_id, "content": text[:6000]}

    return {
        "ok": False,
        "error": "unsupported_mime_type",
        "message": f"Preview text extraction supports Google Docs and plain text files (got {mime_type}).",
    }
