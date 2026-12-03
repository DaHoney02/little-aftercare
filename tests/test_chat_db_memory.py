
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.chat_service import ChatService
from app.db.database import Base
from app.db.models import MessageRecord, User
from app.db.messages.message_repository import (
    create_messages,
    list_chat_messages,
)
from app.schemas.schemas import Message

class FakeLLMClient:
    """模拟大模型，避免测试依赖真实 API 和网络。"""

    def __init__(self):
        self.chat_calls = []
        self.stream_calls = []

    def chat(self, messages):
        # 保存模型实际收到的上下文，方便断言历史记忆。
        self.chat_calls.append(list(messages))
        return "你正在学习 Python。"

    def chat_stream(self, messages):
        self.stream_calls.append(list(messages))
        yield "你正在学习 "
        yield "Python。"


@pytest.fixture
def db_session():
    """创建独立的内存 SQLite 数据库，并创建测试用户。"""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )
    db: Session = TestingSession()

    # 创建测试用户，满足 messages.user_id 外键约束。
    user = User(
        username="test_user",
        password_hash="test_hash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    try:
        yield db, user.id
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_chat_saves_messages_and_reuses_history(db_session):
    """普通聊天：保存本轮消息，并在下一轮读取历史。"""
    db, user_id = db_session

    service = ChatService(db=db)
    fake_llm = FakeLLMClient()
    service.llm_client = fake_llm

    first_answer = service.chat(
        messages=[
            Message(role="user", content="我正在学习 Python。")
        ],
        user_id=user_id,
        session_id="memory_test",
    )

    assert first_answer == "你正在学习 Python。"

    # 数据库里应有第一轮的用户消息和助手回答。
    history = list_chat_messages(
        db,
        "memory_test",
        user_id=user_id,
    )

    assert [item.role for item in history] == ["user", "assistant"]
    assert history[0].content == "我正在学习 Python。"

    # 第二轮使用同一个 session_id，验证模型收到旧历史。
    service.chat(
        messages=[
            Message(role="user", content="我正在学习什么？")
        ],
        user_id=user_id,
        session_id="memory_test",
    )

    second_context = fake_llm.chat_calls[1]

    assert any(
        item.content == "我正在学习 Python。"
        for item in second_context
    )
    assert any(
        item.content == "我正在学习什么？"
        for item in second_context
    )

    # 两轮对话，每轮各有一条用户消息和一条助手回答。
    records = db.scalars(
        select(MessageRecord)
        .where(
            MessageRecord.session_id == "memory_test",
            MessageRecord.user_id == user_id,
        )
        .order_by(MessageRecord.id)
    ).all()

    assert len(records) == 4

def test_stream_chat_saves_complete_answer(db_session):
    """流式聊天：分片输出，但数据库只保存完整助手回答。"""
    db, user_id = db_session

    service = ChatService(db=db)
    fake_llm = FakeLLMClient()
    service.llm_client = fake_llm

    chunks = list(
        service.chat_stream(
            messages=[
                Message(role="user", content="测试流式记忆")
            ],
            user_id=user_id,
            session_id="stream_test",
        )
    )

    assert chunks == ["你正在学习 ", "Python。"]

    history = list_chat_messages(
        db,
        "stream_test",
        user_id=user_id,
    )

    assert len(history) == 2
    assert history[0].role == "user"
    assert history[1].role == "assistant"
    assert history[1].content == "你正在学习 Python。"

def test_chat_history_is_scoped_to_session_owner(db_session):
    db, user_id_1 = db_session

    # 创建第二个测试用户
    user_2 = User(
        username="test_user_2",
        password_hash="test_hash",
    )
    db.add(user_2)
    db.commit()
    db.refresh(user_2)

    user_id_2 = user_2.id

    # 两个用户使用相同的 session_id
    create_messages(
        db=db,
        session_id="shared_session",
        user_id=user_id_1,
        messages=[
            Message(role="user", content="用户一的消息"),
            Message(role="assistant", content="用户一的回答"),
        ],
    )

    create_messages(
        db=db,
        session_id="shared_session",
        user_id=user_id_2,
        messages=[
            Message(role="user", content="用户二的消息"),
            Message(role="assistant", content="用户二的回答"),
        ],
    )

    # 分别读取历史
    history_1 = list_chat_messages(
        db=db,
        session_id="shared_session",
        user_id=user_id_1,
    )

    history_2 = list_chat_messages(
        db=db,
        session_id="shared_session",
        user_id=user_id_2,
    )

    assert len(history_1) == 2
    assert len(history_2) == 2

    assert all("用户一" in item.content for item in history_1)
    assert all("用户二" in item.content for item in history_2)

def test_chat_history_is_scoped_to_user(db_session):
    """相同 session_id 下，不同用户只能读取自己的消息。"""
    db,engine=db_session
    # 1. 创建两个测试用户
    user_a = User(
        username="isolation_user_a",
        password_hash="test_hash",
    )
    user_b = User(
        username="isolation_user_b",
        password_hash="test_hash",
    )

    db.add_all([user_a, user_b])
    db.commit()

    db.refresh(user_a)
    db.refresh(user_b)

    shared_session_id = "shared_database_session"

    # 2. 分别保存两位用户的消息
    create_messages(
        db=db,
        session_id=shared_session_id,
        user_id=user_a.id,
        messages=[
            Message(role="user", content="数据库用户 A 的私有消息"),
        ],
    )

    create_messages(
        db=db,
        session_id=shared_session_id,
        user_id=user_b.id,
        messages=[
            Message(role="user", content="数据库用户 B 的私有消息"),
        ],
    )

    # 3. 分别读取聊天历史
    history_a = list_chat_messages(
        db=db,
        session_id=shared_session_id,
        user_id=user_a.id,
    )

    history_b = list_chat_messages(
        db=db,
        session_id=shared_session_id,
        user_id=user_b.id,
    )

    # 4. 验证相互隔离
    assert len(history_a) == 1
    assert history_a[0].content == "数据库用户 A 的私有消息"

    assert len(history_b) == 1
    assert history_b[0].content == "数据库用户 B 的私有消息"