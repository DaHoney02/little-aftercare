from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.message_api import message_router
from app.core.dependencies import get_current_user
from app.db.database import Base, get_db
from app.db.models import User, MessageRecord

def test_message_api_auth_and_user_isolation():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine)

    Base.metadata.create_all(bind=engine)

    # 创建两个测试用户，满足 messages.user_id 的外键约束。
    with TestingSession() as db:
        user_a = User(
            username="message_user_a",
            password_hash="test_hash",
        )
        user_b = User(
            username="message_user_b",
            password_hash="test_hash",
        )
        db.add_all([user_a, user_b])
        db.commit()
        db.refresh(user_a)
        db.refresh(user_b)

        user_a_id = user_a.id
        user_b_id = user_b.id

    # 用可变变量模拟当前登录用户。
    current_user_id = {"value": user_a_id}

    test_app = FastAPI()
    test_app.include_router(message_router)

    def override_get_db():
        with TestingSession() as db:
            yield db

    def override_get_current_user():
        return SimpleNamespace(id=current_user_id["value"])

    test_app.dependency_overrides[get_db] = override_get_db

    client = TestClient(test_app)

    try:
        # 1. 未登录不能创建消息。
        response = client.post(
            "/messages",
            json={
                "session_id": "shared_session",
                "role": "user",
                "content": "测试消息",
            },
        )
        assert response.status_code == 401

        # 2. 未登录不能查询消息。
        response = client.get(
            "/sessions/shared_session/messages"
        )
        assert response.status_code == 401

        # 模拟用户 A 登录。
        test_app.dependency_overrides[
            get_current_user
        ] = override_get_current_user

        # 3. 用户 A 创建消息。
        response = client.post(
            "/messages",
            json={
                "session_id": "shared_session",
                "role": "user",
                "content": "用户 A 的消息",
            },
        )
        assert response.status_code == 200

        saved = response.json()
        assert saved["content"] == "用户 A 的消息"

        # 4. 数据库中确实保存了用户 A 的 user_id。
        with TestingSession() as db:
            record = db.scalar(
                select(MessageRecord).where(
                    MessageRecord.id == saved["id"]
                )
            )
            assert record.user_id == user_a_id

        # 5. 用户 A 能读取自己的消息。
        response = client.get(
            "/sessions/shared_session/messages"
        )
        assert response.status_code == 200
        assert len(response.json()) == 1

        # 6. 切换为用户 B，不能读取用户 A 的消息。
        current_user_id["value"] = user_b_id

        response = client.get(
            "/sessions/shared_session/messages"
        )
        assert response.status_code == 404

    finally:
        client.close()
        test_app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()