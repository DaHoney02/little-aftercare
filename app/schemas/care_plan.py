
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


class CarePlanItem(BaseModel):
    """售后计划中的一个可执行事项。"""

    id: str
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(
        default="",
        max_length=500,
    )
    source: str = Field(
        default="",
        max_length=300,
    )
    due_date: date | None = None
    # 日期是否经过可靠依据确认。
    due_date_status: Literal[
        "confirmed",
        "needs_confirmation",
        "not_applicable",
    ] = "needs_confirmation"
    reminder_enabled: bool = False
    reminder_at: datetime | None = None
    included: bool = True
    priority: Literal[
        "low",
        "medium",
        "high",
    ] = "medium"

class CarePlanGenerateRequest(BaseModel):
    product_id: int = Field(gt=0)
    message: str = Field(
        default="请为该商品制定完整的售后计划",
        max_length=1000,
    )

class CarePlanUpdateRequest(BaseModel):
    items: list[CarePlanItem] = Field(
        min_length=1,
        max_length=20,
    )

class CarePlanConfirmRequest(BaseModel):
    items: list[CarePlanItem] = Field(
        min_length=1,
        max_length=20,
    )

class CarePlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    plan_id: int
    status: Literal[
        "draft",
        "confirmed",
        "cancelled",
    ]
    product_id: int
    product_name: str
    summary: str
    items: list[CarePlanItem]
    created_at: datetime

class CarePlanConfirmResponse(BaseModel):
    plan_id: int
    status: str
    created_task_count: int
    created_reminder_count: int
    task_ids: list[int]
    message: str
