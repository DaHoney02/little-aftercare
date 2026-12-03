import pytest
from pydantic import ValidationError

from app.tools.query_tools import build_query_products_tool


def test_query_products_injects_current_user_id(monkeypatch):
    """查询工具必须使用服务端注入的 user_id，而不是模型提供的身份。"""
    from app.tools import query_tools

    captured = {}

    def fake_list_products(**kwargs):
        captured.update(kwargs)
        return [], 0

    monkeypatch.setattr(
        query_tools,
        "list_products",
        fake_list_products,
    )

    tool = build_query_products_tool(
        db="fake_db",
        user_id=123,
    )

    result = tool.invoke({
        "keyword": "手机",
    })

    assert captured["user_id"] == 123
    assert captured["db"] == "fake_db"
    assert captured["keyword"] == "手机"
    assert result["result_status"] == "empty"


def test_query_products_returns_empty_status(monkeypatch):
    """没有匹配商品时，应明确返回 empty。"""
    from app.tools import query_tools

    monkeypatch.setattr(
        query_tools,
        "list_products",
        lambda **kwargs: ([], 0),
    )

    tool = build_query_products_tool(
        db="fake_db",
        user_id=1,
    )

    result = tool.invoke({})

    assert result["result_status"] == "empty"
    assert result["items"] == []
    assert result["total"] == 0
    assert result["is_empty"] is True
    assert result["is_out_of_range"] is False


def test_query_products_page_out_of_range(monkeypatch):
    """存在记录但请求页码超出总页数时，应返回 page_out_of_range。"""
    from app.tools import query_tools

    monkeypatch.setattr(
        query_tools,
        "list_products",
        lambda **kwargs: ([], 15),
    )

    tool = build_query_products_tool(
        db="fake_db",
        user_id=1,
    )

    result = tool.invoke({
        "page": 3,
        "page_size": 10,
    })

    assert result["result_status"] == "page_out_of_range"
    assert result["total"] == 15
    assert result["total_pages"] == 2
    assert result["is_out_of_range"] is True


def test_query_products_rejects_invalid_page_size():
    """每页数量超过 Schema 限制时，拒绝执行工具。"""
    tool = build_query_products_tool(
        db="fake_db",
        user_id=1,
    )

    with pytest.raises(ValidationError):
        tool.invoke({
            "page_size": 100,
        })