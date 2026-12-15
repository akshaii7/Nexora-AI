from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.models.user import User
from app.db.session import get_db
from app.services.conversation_service import ConversationService
from app.services.rag_service import delete_document_chunks, store_document_chunks

router = APIRouter(prefix="/rag", tags=["rag"])

MAX_FILE_BYTES = 15 * 1024 * 1024  # 15 MB


@router.post("/upload")
async def upload_rag_document(
    file: UploadFile = File(...),
    conversation_id: int = Form(default=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not file or not file.filename:
        raise HTTPException(status_code=400, detail="File is required.")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="File size exceeds 15 MB limit.")

    target_conv_id = int(conversation_id or 0)
    if target_conv_id <= 0:
        conv_svc = ConversationService(db)
        conv = conv_svc.create_conversation(
            user_id=current_user.id,
            title=f"Doc: {file.filename[:40]}",
        )
        target_conv_id = conv.id

    try:
        result = store_document_chunks(
            conversation_id=target_conv_id,
            filename=file.filename,
            raw_bytes=raw_bytes,
            user_id=current_user.id,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"RAG indexing failed: {exc}") from exc


@router.delete("/clear")
async def clear_rag_document(
    conversation_id: int = Query(default=1),
    filename: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
):
    return delete_document_chunks(
        conversation_id=conversation_id,
        user_id=current_user.id,
        filename=filename,
    )
