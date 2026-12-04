
import logging

from fastapi import APIRouter, Depends, HTTPException,status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import User
from app.schemas.aftercare_plan import AftercarePlan
from app.schemas.care_plan import (
    CarePlanGenerateRequest,
    CarePlanUpdateRequest,
    CarePlanConfirmRequest,
)
from app.services.aftercare_plan_service import CarePlanService


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/agent/care-plans",
    tags=["AI 售后计划"],
)

@router.post(
    "/generate",
    response_model=AftercarePlan,
    summary="生成待确认售后计划",
)
def generate_care_plan(
    data: CarePlanGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """调用售后计划 Service，生成待用户确认的计划。"""

    try:
        logger.info(
            "开始生成售后计划 user_id=%s product_id=%s",
            current_user.id,
            data.product_id,
        )

        service = CarePlanService(db)

        plan = service.generate(
            user_id=current_user.id,
            product_id=data.product_id,
            user_text=data.message,
        )

        logger.info("售后计划生成成功 user_id=%s", current_user.id)
        return plan

    except ValueError as exc:
        logger.exception("售后计划参数或业务校验失败")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        logger.exception("售后计划运行失败")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI 售后计划生成失败，请稍后重试",
        ) from exc

    except Exception:
        logger.exception(
            "售后计划接口发生异常 user_id=%s",
            current_user.id,
        )
        raise


@router.patch("/{plan_id}")
def update_care_plan(
    plan_id: int,
    request: CarePlanUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """保存用户修改后的计划。"""

    service = CarePlanService(db)
    try:
        result = service.update(
            plan_id=plan_id,
            user_id=current_user.id,
            items=request.items,
        )
        db.commit()
        return {
            "message": "计划保存成功",
            "data": result,
        }
    except Exception:
        db.rollback()
        logger.exception(
            "保存售后计划失败 plan_id=%s user_id=%s",
            plan_id,
            current_user.id,
        )
        raise


@router.post("/{plan_id}/confirm")
def confirm_care_plan(
    plan_id: int,
    request: CarePlanConfirmRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """确认计划并创建任务及提醒。"""

    service = CarePlanService(db)
    try:
        result = service.confirm(
            plan_id=plan_id,
            user_id=current_user.id,
            items=request.items,
        )
        db.commit()

        return {
            "message": "售后计划确认成功",
            "data": result,
        }

    except Exception:
        db.rollback()
        logger.exception(
            "确认售后计划失败 plan_id=%s user_id=%s",
            plan_id,
            current_user.id,
        )
        raise
