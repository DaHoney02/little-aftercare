from typing import Any
from typing_extensions import TypedDict


class PlanState(TypedDict, total=False):
    user_id: int
    user_text: str
    product_id:int|None
    facts: dict[str, Any]
    plan: dict[str, Any]
