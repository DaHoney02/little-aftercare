
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.db.models import User, Product, AftercareRecord, Task
from app.graphs import query_graph
from app.tools.registry import build_query_tools


@pytest.fixture
def db_session():
    """
    创建独立的内存 SQLite 数据库。

    测试结束后销毁数据库，不影响开发环境中的 PostgreSQL 数据。
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSession = sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )

    db = TestingSession()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_query_tools_only_return_current_users_data(db_session):
    """
    验证商品、售后记录、任务三个查询工具的用户数据隔离。

    测试内容：
    1. 用户 A 和用户 B 分别拥有自己的业务数据。
    2. 使用用户 A 的身份创建查询工具。
    3. 三个工具都只能返回用户 A 的数据。
    4. 即使调用时额外传入用户 B 的 user_id，
       也不能覆盖工具闭包中绑定的用户 A。
    """

    # --------------------------------------------------
    # 一、创建两个测试用户
    # --------------------------------------------------

    user_a = User(
        username="isolation_user_a",
        password_hash="test_hash_a",
    )

    user_b = User(
        username="isolation_user_b",
        password_hash="test_hash_b",
    )

    db_session.add_all([user_a, user_b])
    db_session.flush()

    # --------------------------------------------------
    # 二、分别创建两个用户的商品
    # --------------------------------------------------

    product_a = Product(
        user_id=user_a.id,
        name="用户A的测试手机",
        brand="测试品牌A",
        category="数码产品",
    )

    product_b = Product(
        user_id=user_b.id,
        name="用户B的测试电脑",
        brand="测试品牌B",
        category="数码产品",
    )

    db_session.add_all([product_a, product_b])
    db_session.flush()

    # --------------------------------------------------
    # 三、分别创建两个用户的售后记录
    # --------------------------------------------------

    aftercare_a = AftercareRecord(
        user_id=user_a.id,
        product_id=product_a.id,
        session_id="session_user_a",
        title="用户A的售后记录",
        platform="测试平台A",
        status="pending",
    )

    aftercare_b = AftercareRecord(
        user_id=user_b.id,
        product_id=product_b.id,
        session_id="session_user_b",
        title="用户B的售后记录",
        platform="测试平台B",
        status="pending",
    )

    db_session.add_all([aftercare_a, aftercare_b])

    # --------------------------------------------------
    # 四、分别创建两个用户的任务
    # --------------------------------------------------

    task_a = Task(
        user_id=user_a.id,
        product_id=product_a.id,
        aftercare_id=aftercare_a.id,
        title="用户A的测试任务",
        source_type="manual",
        status="pending",
        priority="medium",
    )

    task_b = Task(
        user_id=user_b.id,
        product_id=product_b.id,
        aftercare_id=aftercare_b.id,
        title="用户B的测试任务",
        source_type="manual",
        status="pending",
        priority="medium",
    )

    db_session.add_all([task_a, task_b])
    db_session.flush()

    # --------------------------------------------------
    # 五、以用户 A 的身份构建查询工具
    # --------------------------------------------------

    tools = build_query_tools(
        db=db_session,
        user_id=user_a.id,
    )

    tools_by_name = {
        tool.name: tool
        for tool in tools
    }

    # --------------------------------------------------
    # 六、验证三个工具都无法接收 user_id 参数
    # --------------------------------------------------

    for tool in tools:
        assert "user_id" not in tool.args, (
            f"{tool.name} 不应该向大模型暴露 user_id"
        )

    # --------------------------------------------------
    # 七、调用工具，并尝试传入用户 B 的 user_id
    # --------------------------------------------------

    # 注意：
    # user_id 不属于工具 Schema 的合法字段。
    # 即使调用方额外传入，工具也不能改变闭包绑定的用户身份。

    products_result = tools_by_name["query_products"].invoke({
        "page": 1,
        "page_size": 20,
        "user_id": user_b.id,
    })

    aftercare_result = tools_by_name["query_aftercare_records"].invoke({
        "page": 1,
        "page_size": 20,
        "user_id": user_b.id,
    })

    tasks_result = tools_by_name["query_tasks"].invoke({
        "page": 1,
        "page_size": 20,
        "user_id": user_b.id,
    })

    # --------------------------------------------------
    # 八、验证商品数据隔离
    # --------------------------------------------------

    product_items = products_result["items"]

    assert len(product_items) == 1
    assert product_items[0]["name"] == "用户A的测试手机"
    assert all(
        item["name"] != "用户B的测试电脑"
        for item in product_items
    )

    # --------------------------------------------------
    # 九、验证售后记录数据隔离
    # --------------------------------------------------

    aftercare_items = aftercare_result["items"]

    assert len(aftercare_items) == 1
    assert aftercare_items[0]["title"] == "用户A的售后记录"
    assert all(
        item["title"] != "用户B的售后记录"
        for item in aftercare_items
    )

    # --------------------------------------------------
    # 十、验证任务数据隔离
    # --------------------------------------------------

    task_items = tasks_result["items"]

    assert len(task_items) == 1
    assert task_items[0]["title"] == "用户A的测试任务"
    assert all(
        item["title"] != "用户B的测试任务"
        for item in task_items
    )


def test_query_graph_stops_after_max_tool_call_rounds(monkeypatch):
    """验证 Agent 不会无限循环调用工具。"""

    from app.graphs.query_graph import MAX_TOOL_CALL_ROUNDS

    def fake_query_products():
        return {"items": [{"id": 1, "name": "测试商品"}]}

    fake_tool = StructuredTool.from_function(
        func=fake_query_products,
        name="query_products",
        description="查询商品",
    )

    monkeypatch.setattr(
        query_graph,
        "build_query_tools",
        lambda db, user_id: [fake_tool],
    )

    class RepeatingLLM:
        """模拟每轮都要求继续调用工具的模型。"""

        def __init__(self):
            self.call_count = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.call_count += 1

            return AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "query_products",
                        "args": {},
                        "id": f"call_{self.call_count}",
                        "type": "tool_call",
                    }
                ],
            )

    fake_llm = RepeatingLLM()

    graph = query_graph.build_query_graph(
        db=None,
        user_id=1,
        llm=fake_llm,
    )

    result = graph.invoke(
        {
            "messages": [
                HumanMessage(content="一直查询商品")
            ]
        },
        config={"recursion_limit": 12},
    )

    # 模型只允许发起 MAX_TOOL_CALL_ROUNDS 轮调用。
    assert fake_llm.call_count == MAX_TOOL_CALL_ROUNDS

    # 最终由 Agent 返回上限提示，而不是继续请求工具。
    assert isinstance(result["messages"][-1], AIMessage)
    assert "达到查询步骤上限" in result["messages"][-1].content

