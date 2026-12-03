def test_query_graph_supports_multiple_tools(monkeypatch):
    """
    验证 Agent 能够在同一轮任务中调用多个查询工具，
    并根据工具结果生成最终回答。
    """
    from langchain_core.messages import AIMessage, HumanMessage
    from langchain_core.tools import StructuredTool
    from app.graphs import query_graph

    # 模拟商品查询工具
    def fake_query_products():
        return {
            "items": [
                {"id": 1, "name": "测试手机"}
            ]
        }

    # 模拟任务查询工具
    def fake_query_tasks():
        return {
            "items": [
                {"id": 1, "title": "检查手机退货期限"}
            ]
        }

    product_tool = StructuredTool.from_function(
        func=fake_query_products,
        name="query_products",
        description="查询商品",
    )

    task_tool = StructuredTool.from_function(
        func=fake_query_tasks,
        name="query_tasks",
        description="查询任务",
    )

    # 替换真实工具注册过程
    monkeypatch.setattr(
        query_graph,
        "build_query_tools",
        lambda db, user_id: [
            product_tool,
            task_tool,
        ],
    )

    class FakeLLM:
        def __init__(self):
            self.call_count = 0

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.call_count += 1

            # 第一轮：同时调用两个工具
            if self.call_count == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "query_products",
                            "args": {},
                            "id": "call_product",
                            "type": "tool_call",
                        },
                        {
                            "name": "query_tasks",
                            "args": {},
                            "id": "call_task",
                            "type": "tool_call",
                        },
                    ],
                )

            # 第二轮：整合工具结果
            return AIMessage(
                content="你有一个商品：测试手机；"
                        "还有一个待办任务：检查手机退货期限。",
            )

    fake_llm = FakeLLM()

    graph = query_graph.build_query_graph(
        db=None,
        user_id=1,
        llm=fake_llm,
    )

    result = graph.invoke(
        {
            "messages": [
                HumanMessage(
                    content="查询商品和待办任务"
                )
            ]
        },
        config={
            "recursion_limit": 12,
        },
    )

    final_message = result["messages"][-1]

    assert isinstance(final_message, AIMessage)
    assert "测试手机" in final_message.content
    assert "检查手机退货期限" in final_message.content

    # 第一轮调用工具，第二轮生成最终回答
    assert fake_llm.call_count == 2