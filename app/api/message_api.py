from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.db.messages.message_repository import (
    create_message,
    list_messages,
)
from app.db.messages.message_schemas import MessageRead, MessageCreate

message_router = APIRouter(tags=["messages"])

@message_router.post(
    "/messages",
    response_model=MessageRead,
)
def save_message(
    request: MessageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """保存消息，用户身份从 JWT 获取。"""
    return create_message(
        db=db,
        session_id=request.session_id,
        user_id=current_user.id,
        role=request.role,
        content=request.content,
    )

@message_router.get(
    "/sessions/{session_id}/messages",
    response_model=list[MessageRead],
)
def read_messages(
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询当前登录用户自己的会话消息。"""
    messages = list_messages(
        db=db,
        session_id=session_id,
        user_id=current_user.id,
    )

    if not messages:
        raise HTTPException(
            status_code=404,
            detail="该会话暂无消息",
        )

    return messages