from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, ConfigDict


class PlanStepDraft(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=2, max_length=500)
    priority: Literal["low", "medium", "high"] = "medium"
    suggested_date: date | None = None


class AftercarePlanDraft(BaseModel):
    summary: str = Field(min_length=2, max_length=800)
    steps: list[PlanStepDraft] = Field(max_length=8)
    questions: list[str] = Field(default_factory=list, max_length=8)


class PlanEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["deadline", "credential", "task", "status"]
    detail: str = Field(min_length=1, max_length=300)


class AftercarePlan(BaseModel):
    """经过业务事实验证、等待用户确认的售后计划。"""

    status: Literal["pending_confirmation"] = "pending_confirmation"
    product_id: int | None = None
    aftercare_id: int | None = None
    product_name: str
    title: str
    risk_level: Literal["low", "medium", "high"]
    summary: str
    evidence: list[PlanEvidence]
    steps: list[PlanStepDraft]
    questions: list[str]


class CarePlanGenerateRequest(BaseModel):
    """生成售后计划的请求参数。"""

    product_id: int | None = Field(default=None, ge=1)
    user_text: str = Field(default="", max_length=2000)

