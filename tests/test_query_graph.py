
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import StructuredTool

from app.graphs import query_graph

class FakeLLM:
    """模拟模型：按顺序返回预设响应。"""

    def __init__(self, responses):
        self.responses = iter(responses)
        self.received_messages = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.received_messages.append(messages)
        return next(self.responses)


def make_tool(name, func):
    """创建供 LangGraph ToolNode 执行的测试工具。"""
    return StructuredTool.from_function(
        func=func,
        name=name,
        description=f"测试工具：{name}",
    )


def make_tool_call(name, call_id, args=None):
    return {
        "name": name,
        "args": args or {},
        "id": call_id,
        "type": "tool_call",
    }


def build_graph(monkeypatch, tools, llm):
    """替换真实工具注册逻辑，构建测试用 Graph。"""
    monkeypatch.setattr(
        query_graph,
        "build_query_tools",
        lambda db, user_id: tools,
    )
    return query_graph.build_query_graph(
        db=object(),
        user_id=123,
        llm=llm,
    )


def test_query_graph_supports_multiple_tool_calls(monkeypatch):
    """同一轮可以同时调用多个工具，并整合结果。"""
    executed = []

    def query_products():
        executed.append("products")
        return {"items": ["商品A"]}

    def query_tasks():
        executed.append("tasks")
        return {"items": ["任务A"]}

    tools = [
        make_tool("query_products", query_products),
        make_tool("query_tasks", query_tasks),
    ]

    llm = FakeLLM([
        AIMessage(
            content="",
            tool_calls=[
                make_tool_call("query_products", "call_1"),
                make_tool_call("query_tasks", "call_2"),
            ],
        ),
        AIMessage(content="已查询商品和任务。"),
    ])

    graph = build_graph(monkeypatch, tools, llm)

    result = graph.invoke({
        "messages": [HumanMessage(content="查询我的商品和任务")]
    })

    assert set(executed) == {"products", "tasks"}
    assert result["messages"][-1].content == "已查询商品和任务。"


def test_query_graph_handles_empty_tool_result(monkeypatch):
    """工具返回空数据后，模型仍能正常生成最终回答。"""

    tool = make_tool(
        "query_products",
        lambda: {
            "result_status": "empty",
            "items": [],
            "total": 0,
        },
    )

    llm = FakeLLM([
        AIMessage(
            content="",
            tool_calls=[
                make_tool_call("query_products", "call_1")
            ],
        ),
        AIMessage(content="没有找到符合条件的商品。"),
    ])

    graph = build_graph(monkeypatch, [tool], llm)

    result = graph.invoke({
        "messages": [HumanMessage(content="查询我的商品")]
    })

    assert result["messages"][-1].content == "没有找到符合条件的商品。"


def test_query_graph_handles_tool_exception(monkeypatch):
    """工具异常由 ToolNode 转换为工具错误消息，工作流继续运行。"""

    def broken_tool():
        raise RuntimeError("模拟工具执行失败")

    tool = make_tool("query_products", broken_tool)

    llm = FakeLLM([
        AIMessage(
            content="",
            tool_calls=[
                make_tool_call("query_products", "call_1")
            ],
        ),
        AIMessage(content="查询暂时失败，请稍后重试。"),
    ])

    graph = build_graph(monkeypatch, [tool], llm)

    result = graph.invoke({
        "messages": [HumanMessage(content="查询我的商品")]
    })

    tool_messages = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
    ]

    assert len(tool_messages) == 1
    assert "模拟工具执行失败" in tool_messages[0].content
    assert result["messages"][-1].content == "查询暂时失败，请稍后重试。"


def test_query_graph_stops_after_max_tool_call_rounds(monkeypatch):
    """连续请求工具时，达到 3 轮后停止继续调用。"""
    executed = []

    def query_products():
        executed.append(1)
        return {"items": ["商品A"]}

    tool = make_tool("query_products", query_products)

    class RepeatedToolCallLLM:
        def __init__(self):
            self.count = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.count += 1
            return AIMessage(
                content="",
                tool_calls=[
                    make_tool_call(
                        "query_products",
                        f"call_{self.count}",
                    )
                ],
            )

    llm = RepeatedToolCallLLM()
    graph = build_graph(monkeypatch, [tool], llm)

    result = graph.invoke({
        "messages": [HumanMessage(content="反复查询商品")]
    })

    assert len(executed) == 3
    assert "达到查询步骤上限" in result["messages"][-1].content