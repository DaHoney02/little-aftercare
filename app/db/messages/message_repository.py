"""数据库的CRUR（增删查改）"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import MessageRecord
from app.schemas.schemas import Message

def create_message(
    db: Session,
    session_id: str,
    user_id:int,
    role: str,
    content: str,
) -> MessageRecord:
    """创建消息，并绑定所属用户"""
    message = MessageRecord(
        user_id=user_id,
        session_id=session_id,
        role=role,
        content=content,
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def create_messages(
        db:Session,
        session_id:str,
        user_id:int,
        messages:list[Message],
)->None:
    """批量新增一轮对话。所有消息假如同一事务，再统一提交"""

    if not messages:
        return

    records=[
        MessageRecord(
            session_id=session_id,
            user_id=user_id,
            role=message.role,
            content=message.content
        )for message in messages
    ]

    try:
        db.add_all(records)  #只将对象加入当前Session，暂不逐条提交
        db.commit()  #提交消息
    except Exception:
        db.rollback()  #发生数据库错误时回滚当前事务
        raise

def get_message(
        db:Session,
        message_id:int,
)->MessageRecord | None:
    """按消息ID查询一条消息"""
    return db.get(MessageRecord,message_id)


def list_messages(
        db:Session,
        session_id:str,
        user_id:int,
)->list[MessageRecord]:
    """按会话查询消息；提供 user_id 时同时限制会话归属。"""
    statement=(
        select(MessageRecord)
        .where(MessageRecord.session_id==session_id,MessageRecord.user_id==user_id)
        .order_by(MessageRecord.created_at,MessageRecord.id)
    )
    if user_id is not None:
        statement = statement.where(MessageRecord.user_id == user_id)
    # db.scalars(statement).all()---获取查询结果
    return list(db.scalars(statement).all())

def update_message(
        db:Session,
        message_id:int,
        new_content:str
)->MessageRecord | None:
    """修改消息内容"""
    # db.get(model,id)---按主键查询
    message=db.get(MessageRecord,message_id)
    if message is None:
        return None

    message.content=new_content
    db.commit()
    db.refresh(message)
    return message

def delete_message(
        db:Session,
        message_id:int,
)->bool:
    """删除消息：返回是否找到并删除消息"""
    message=db.get(MessageRecord,message_id)
    if message is None:
        return False

    db.delete(message)
    db.commit()
    return True


def list_chat_messages(
    db: Session,
    session_id: str,
    user_id: int,
) -> list[Message]:
    """
    读取当前用户指定会话的聊天历史。

    必须同时校验 session_id 和 user_id，
    防止不同用户通过相同 session_id 读取彼此的消息。
    """

    statement = (
        select(MessageRecord)
        .where(
            MessageRecord.session_id == session_id,
            MessageRecord.user_id == user_id,
        )
        .order_by(
            MessageRecord.created_at,
            MessageRecord.id,
        )
    )

    records = db.scalars(statement).all()

    return [
        Message(
            role=record.role,
            content=record.content,
        )
        for record in records
    ]


