import pytest

from app.chat_service import ChatService
from app.schemas.schemas import Message
from app.seession_store import session_store


class FakeStreamLLM:
    """模拟流式模型，记录底层生成器是否正常关闭。"""

    def __init__(self, should_raise=False):
        self.should_raise = should_raise
        self.stream_closed = False

    def chat_stream(self, messages):
        try:
            yield "第一段回答"

            if self.should_raise:
                raise RuntimeError("模拟模型生成异常")

            yield "第二段回答"

        finally:
            # 无论正常结束、异常还是外部关闭，都应执行。
            self.stream_closed = True


@pytest.fixture
def chat_service():
    """创建不依赖真实模型 API 的 ChatService。"""

    user_id = 101
    session_id = "stream_lifecycle_test"

    # 清理可能残留的测试会话。
    session_store._sessions.pop((user_id, session_id), None)

    service = ChatService()
    fake_llm = FakeStreamLLM()

    service.llm_client = fake_llm

    # 当前测试只关注普通流式生成，不测试售后意图分流。
    service._handle_aftercare_intent = lambda **kwargs: None

    yield service, fake_llm, user_id, session_id

    # 测试结束后清理内存会话。
    session_store._sessions.pop((user_id, session_id), None)


def test_stream_normal_completion_saves_complete_messages(chat_service):
    """正常消费完整个流后，应保存一条用户消息和一条完整回答。"""

    service, fake_llm, user_id, session_id = chat_service

    chunks = list(
        service.chat_stream(
            messages=[
                Message(role="user", content="测试正常流式保存")
            ],
            user_id=user_id,
            session_id=session_id,
        )
    )

    assert chunks == ["第一段回答", "第二段回答"]

    history = session_store.get_messages(session_id, user_id)

    assert len(history) == 2
    assert history[0].role == "user"
    assert history[0].content == "测试正常流式保存"

    assert history[1].role == "assistant"
    assert history[1].content == "第一段回答第二段回答"

    assert fake_llm.stream_closed is True


def test_stream_close_early_does_not_save_messages(chat_service):
    """客户端提前关闭流时，不应保存不完整回答。"""

    service, fake_llm, user_id, session_id = chat_service

    stream = service.chat_stream(
        messages=[
            Message(role="user", content="测试提前关闭")
        ],
        user_id=user_id,
        session_id=session_id,
    )

    # 只消费第一段回答。
    assert next(stream) == "第一段回答"

    # 模拟客户端断开连接。
    stream.close()

    history = session_store.get_messages(session_id, user_id)

    # 本轮没有正常完成，用户消息和助手消息都不应保存。
    assert history == []

    # 底层模型生成器也必须关闭。
    assert fake_llm.stream_closed is True


def test_stream_model_error_does_not_save_messages(chat_service):
    """模型生成中途异常时，不应保存不完整回答。"""

    service, fake_llm, user_id, session_id = chat_service

    fake_llm.should_raise = True

    with pytest.raises(RuntimeError, match="模拟模型生成异常"):
        list(
            service.chat_stream(
                messages=[
                    Message(role="user", content="测试模型异常")
                ],
                user_id=user_id,
                session_id=session_id,
            )
        )

    history = session_store.get_messages(session_id, user_id)

    assert history == []
    assert fake_llm.stream_closed is True


def test_business_stream_close_early_does_not_save_messages(chat_service):
    """业务回答分支提前关闭时，也不应保存本轮消息。"""

    service, _, user_id, session_id = chat_service

    service._handle_aftercare_intent = (
        lambda **kwargs: "这是一个完整的业务回答"
    )

    stream = service.chat_stream(
        messages=[
            Message(role="user", content="查询我的售后记录")
        ],
        user_id=user_id,
        session_id=session_id,
    )

    assert next(stream) == "这是一个完整的业务回答"

    # 在 yield 之后、保存之前关闭外层生成器。
    stream.close()

    history = session_store.get_messages(session_id, user_id)

    assert history == []


def test_business_stream_normal_completion_saves_messages(chat_service):
    """业务回答分支正常消费完成后，应保存完整消息。"""

    service, _, user_id, session_id = chat_service

    service._handle_aftercare_intent = (
        lambda **kwargs: "这是一个完整的业务回答"
    )

    chunks = list(
        service.chat_stream(
            messages=[
                Message(role="user", content="查询我的售后记录")
            ],
            user_id=user_id,
            session_id=session_id,
        )
    )

    assert chunks == ["这是一个完整的业务回答"]

    history = session_store.get_messages(session_id, user_id)

    assert len(history) == 2
    assert history[0].role == "user"
    assert history[1].role == "assistant"
    assert history[1].content == "这是一个完整的业务回答"