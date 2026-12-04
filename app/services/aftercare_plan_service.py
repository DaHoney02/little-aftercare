import json
import logging
from datetime import datetime, timezone

from langchain_openai import ChatOpenAI
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.aftercare.aftercare_respository import list_records
from app.db.product_cred_repos import ProductCredRepository
from app.db.products.product_repository import list_products
from app.db.tasks.task_repository import TaskRepository
from app.graphs.aftercare_plan_graph import build_aftercare_plan_graph
from app.schemas.aftercare_plan import AftercarePlan, AftercarePlanDraft, PlanEvidence, PlanStepDraft

logger = logging.getLogger(__name__)


class CarePlanService:
    """使用用户数据和确定性规则生成待确认售后行动计划。"""

    def __init__(self, db: Session):
        self.db = db

    def generate(
            self,
            *,
            user_id: int,
            user_text: str,
            product_id:int|None=None,
            llm=None
    ) -> AftercarePlan:
        graph = build_aftercare_plan_graph(self, llm=llm)
        result = graph.invoke({"user_id": user_id, "user_text": user_text,"product_id":product_id})
        plan = AftercarePlan.model_validate(result["plan"])
        known_records = {item["aftercare_id"] for item in result["facts"]["records"]}
        facts = result["facts"]
        known_product_ids = {
            item["product_id"]
            for item in facts.get("records", [])
            if item.get("product_id") is not None
        }

        product = facts.get("product")
        if product and product.get("product_id") is not None:
            known_product_ids.add(product["product_id"])

        if plan.product_id is not None and plan.product_id not in known_product_ids:
            raise ValueError("售后计划引用了当前查询结果之外的商品")
        if plan.aftercare_id is not None and plan.aftercare_id not in known_records:
            raise ValueError("售后计划引用了当前查询结果之外的记录")
        return plan

    def collect_facts(
            self,
            user_id: int,
            user_text: str,
            product_id:int | None=None,
    ) -> dict:
        records, _ = list_records(
            self.db, user_id=user_id, limit=200, sort_by="created_at", sort_order="desc"
        )
        products, _ = list_products(self.db, user_id=user_id, page=1, page_size=100)
        credentials = ProductCredRepository.list_by_user(self.db, user_id)
        tasks = TaskRepository(self.db).list_tasks(user_id=user_id, page=1, page_size=100)
        tasks = tasks[0] if isinstance(tasks, tuple) else tasks.get("items", [])

        product_by_id = {item.id: item for item in products}
        credential_product_ids = {item.product_id for item in credentials if item.product_id}
        active_tasks = [item for item in tasks if item.status not in {"completed", "cancelled"}]
        active_record_ids = {item.aftercare_id for item in active_tasks if item.aftercare_id}
        text = user_text.casefold()

        candidates = [item for item in records if item.status != "completed"]
        if product_id is not None:
            selected_product=next(
                (item for item in products if item.id==product_id),
                None,
            )
            if selected_product is None:
                raise ValueError("商品不存在或无权访问")
            candidates=[
                item for item in candidates
                if item.product_id==product_id
            ]

        matched = []
        for record in candidates:
            product = product_by_id.get(record.product_id)
            names = [record.title or "", product.name if product else ""]
            if any(len(name.strip()) >= 2 and name.casefold() in text for name in names):
                matched.append(record)
        # 只在商品名称唯一匹配时自动关联；歧义时要求用户补充信息。
        selected = matched if len(matched) == 1 else (
            candidates if not matched and len(candidates) == 1 else []
        )

        today = datetime.now(timezone.utc).date()
        items = []
        for record in selected[:5]:
            product = product_by_id.get(record.product_id)
            deadlines = []
            for kind, deadline in (("退货", record.return_deadline), ("保修", record.warranty_deadline)):
                if deadline:
                    days = (deadline - today).days
                    deadlines.append({"kind": kind, "date": deadline.isoformat(), "days_remaining": days})
            has_credential = record.product_id in credential_product_ids if record.product_id else False
            items.append({
                "aftercare_id": record.id,
                "product_id": record.product_id,
                "product_name": (product.name if product else None) or record.title or "未命名商品",
                "status": record.status,
                "deadlines": deadlines,
                "has_linked_credential": has_credential,
                "has_active_task": record.id in active_record_ids,
            })

        return {
            "today": today.isoformat(),
            "product": (
                {
                    "product_id": selected_product.id,
                    "product_name": selected_product.name,
                    "brand": selected_product.brand,
                    "model": selected_product.model,
                    "category": selected_product.category,
                    "purchase_date": (
                        selected_product.purchase_date.isoformat()
                        if selected_product.purchase_date else None
                    ),
                }
                if product_id is not None else None
            ),
            "records": items,
        }

    @staticmethod
    def assess(facts: dict) -> tuple[str, list[PlanEvidence]]:
        risk = "low"
        evidence: list[PlanEvidence] = []
        records = facts.get("records", [])
        for record in records:
            for deadline in record["deadlines"]:
                days = deadline["days_remaining"]
                if days < 0:
                    risk = "high"
                    evidence.append(PlanEvidence(kind="deadline", detail=f"{record['product_name']}的{deadline['kind']}期限已过期 {abs(days)} 天"))
                elif days <= 3:
                    risk = "high"
                    evidence.append(PlanEvidence(kind="deadline", detail=f"{record['product_name']}的{deadline['kind']}期限剩余 {days} 天"))
                elif days <= 7 and risk != "high":
                    risk = "medium"
                    evidence.append(PlanEvidence(kind="deadline", detail=f"{record['product_name']}的{deadline['kind']}期限剩余 {days} 天"))
            if not record["has_linked_credential"]:
                if risk != "high":
                    risk = "medium"
                evidence.append(
                    PlanEvidence(
                        kind="credential",
                        detail=f"未找到与{record['product_name']}关联的购物凭证",
                    )
                )
            if record["has_active_task"]:
                evidence.append(
                    PlanEvidence(
                        kind="task",
                        detail=(
                            f"{record['product_name']}已有未完成售后任务，"
                            "生成建议时应避免重复行动"
                        ),
                    )
                )
        if not records:
            evidence.append(PlanEvidence(kind="status", detail="当前账户没有找到可用于制定计划的未完成售后记录"))
        return risk, evidence

    @staticmethod
    @staticmethod
    def compose_plan(facts: dict, user_text: str, llm=None) -> AftercarePlan:
        records = facts.get("records", [])
        product = facts.get("product")

        # 没有商品，也没有可用售后记录，无法确定计划对象。
        if not product and not records:
            return AftercarePlan(
                product_name="",
                title="需要补充售后信息",
                risk_level="low",
                summary="当前没有找到可用于制定计划的商品或售后记录，请先选择商品或补充信息。",
                evidence=[
                    PlanEvidence(
                        kind="status",
                        detail="未找到可用于制定计划的商品或售后记录",
                    )
                ],
                steps=[],
                questions=["你想处理哪件商品？"],
            )

        # 有商品但没有售后记录：生成资料补充型计划。
        if product and not records:
            missing_fields = []

            if not product.get("purchase_date"):
                missing_fields.append("购买日期")
            if not product.get("purchase_channel"):
                missing_fields.append("购买渠道")
            if not product.get("description"):
                missing_fields.append("商品详细信息")

            evidence = [
                PlanEvidence(
                    kind="status",
                    detail="当前商品没有关联的未完成售后记录，暂时无法确认具体售后期限",
                )
            ]

            if not product.get("purchase_date"):
                evidence.append(
                    PlanEvidence(
                        kind="status",
                        detail="商品购买日期尚未记录，退货及保修期限需要核实",
                    )
                )

            if not product.get("purchase_channel"):
                evidence.append(
                    PlanEvidence(
                        kind="status",
                        detail="商品购买渠道尚未记录，需要补充订单或商家信息",
                    )
                )

            return AftercarePlan(
                product_id=product["product_id"],
                product_name=product["product_name"],
                title=f"{product['product_name']}售后资料补充计划",
                risk_level="low",
                summary=(
                    "当前商品尚未关联未完成售后记录。"
                    "建议先补充购买信息和购物凭证，再核实退货及保修政策。"
                ),
                evidence=evidence,
                steps=[
                    PlanStepDraft(
                        title="核实商品购买日期",
                        description="查看订单详情或购物凭证，确认实际购买日期；未确认前不要推算售后截止日期。",
                        priority="medium",
                    ),
                    PlanStepDraft(
                        title="补充购物凭证",
                        description="整理订单截图、发票或支付记录，并关联到当前商品。",
                        priority="medium",
                    ),
                    PlanStepDraft(
                        title="核实商家售后政策",
                        description="查看商家退货规则及商品保修政策，确认具体期限和适用条件。",
                        priority="medium",
                    ),
                ],
                questions=[
                    "是否已经找到该商品的购买订单或发票？",
                    "是否需要处理退货、换货或保修问题？",
                    *(
                        ["能否补充商品购买日期？"]
                        if not product.get("purchase_date") else []
                    ),
                ],
            )

        # 有售后记录：沿用现有风险评估和 LLM 结构化生成逻辑。
        chosen = records[0]
        focus_facts = {
            "today": facts["today"],
            "records": [chosen],
        }

        risk, evidence = CarePlanService.assess(focus_facts)

        if llm is None:
            llm = ChatOpenAI(
                model=settings.MODEL_NAME,
                api_key=settings.DASHSCOPE_API_KEY,
                base_url=settings.DASHSCOPE_BASE_URL,
                temperature=0,
                timeout=30,
            )

        structured_llm = llm.with_structured_output(AftercarePlanDraft)

        prompt = (
            "根据以下真实业务事实，为用户提出可执行的售后步骤。\n"
            "不要改变风险等级、期限、商品或记录 ID；不要声称已执行操作；"
            "已有未完成任务时避免重复安排；不确定事项写入 questions。\n"
            f"用户需求：{user_text}\n"
            f"业务事实：{json.dumps(focus_facts, ensure_ascii=False)}\n"
            f"规则风险等级：{risk}\n"
            f"规则证据：{[item.model_dump() for item in evidence]}"
        )

        try:
            draft = structured_llm.invoke(prompt)
            if not isinstance(draft, AftercarePlanDraft):
                draft = AftercarePlanDraft.model_validate(draft)
        except Exception as exc:
            logger.exception("售后计划生成失败")
            raise RuntimeError(
                "暂时无法生成经过校验的售后计划，请稍后重试。"
            ) from exc

        return AftercarePlan(
            product_id=chosen["product_id"],
            aftercare_id=chosen["aftercare_id"],
            product_name=chosen["product_name"],
            title=f"{chosen['product_name']}售后处理计划",
            risk_level=risk,
            summary=draft.summary,
            evidence=evidence,
            steps=draft.steps,
            questions=draft.questions,
        )
