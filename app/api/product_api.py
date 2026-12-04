from typing import Literal
from uuid import uuid4

from fastapi import APIRouter,status,HTTPException,UploadFile, File
from pydantic import BaseModel, Field

from fastapi.params import Depends, Query
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import Product, User
from app.db.aftercare.pending_aftercare_repository import get_pending, save_pending
from app.db.products.product_repository import (
    create_product,
    list_products,
    get_product,
    update_product,
    delete_product,
    list_product_aftercare_records,
    list_product_credentials,
    list_product_tasks,
)
from app.schemas.product import (
    ProductResponse,
    ProductCreate,
    ProductPageResponse,
    ProductUpdate,
    ProductDetailResponse,
)
from app.services.file_storage import FileStorageError, MAX_FILE_SIZE,file_storage
from app.services.product_image_extractor import ProductImageExtractionError, ProductImageExtractor
from app.services.aftercare_plan_service import CarePlanService
from app.utils.pagination import calculate_total_pages

router=APIRouter(
    prefix="/products",
    tags=["商品档案"]
)


class ProductAftercareAdviceRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(default="请分析这件商品的售后风险并给出下一步建议", max_length=1000)


@router.post("/{product_id}/aftercare-advice", summary="生成商品售后建议")
def generate_product_aftercare_advice(
    product_id: int,
    data: ProductAftercareAdviceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """在商品详情上下文生成建议；确认任务沿用聊天待确认流程。"""
    pending = get_pending(db, current_user.id, data.session_id)
    if pending:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该会话已有待确认操作，请先在 AI 助手中确认或取消。",
        )
    try:
        plan = CarePlanService(db).generate(
            user_id=current_user.id,
            product_id=product_id,
            user_text=data.message,
        )
        if plan.steps:
            save_pending(
                db=db,
                user_id=current_user.id,
                session_id=data.session_id,
                candidate={
                    "action": "create_plan_tasks",
                    "data": {
                        "product_id": plan.product_id,
                        "aftercare_id": plan.aftercare_id,
                        "plan_key": uuid4().hex,
                        "steps": [step.model_dump(mode="json") for step in plan.steps],
                    },
                },
            )
            db.commit()
        return plan.model_dump(mode="json")
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="暂时无法生成售后建议，请稍后重试。",
        ) from exc
    except Exception:
        db.rollback()
        raise

def _or_404(product:Product | None)->Product:
    """商品不存在时，统抛出HTTP 404异常"""
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="商品不存在"
        )
    return product

@router.post(
    "",
    response_model=ProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="创建商品档案"
)
def create_product_api(
        data:ProductCreate,
        db:Session=Depends(get_db),
        current_user:User=Depends(get_current_user)
)->Product:
    product=create_product(
        db=db,
        data=data,
        user_id=current_user.id
    )
    db.commit()
    db.refresh(product)
    return product

@router.get(
    "",
    response_model=ProductPageResponse,
    summary="查询商品档案"
)
def list_product_api(
        page:int=Query(1,ge=1),
        page_size:int=Query(10,ge=1,le=100),
        keyword: str | None = Query(None, max_length=100),
        category: str | None = Query(None, max_length=100),
        sort_by: Literal["created_at", "updated_at", "name","purchase_date", "purchase_price"] = "created_at",
        sort_order: Literal["asc", "desc"] = "desc",
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    products,total=list_products(
        db=db,
        user_id=current_user.id,
        page=page,
        page_size=page_size,
        keyword=keyword,
        category=category,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return {
        "items": products,
        "total": total,
        "page": page,
        "page_size": page_size,
        # total=0 时自然得 0，不需要 if 判断
        "total_pages": calculate_total_pages(total, page_size),
    }

@router.get(
    "/{product_id}",
    response_model=ProductDetailResponse,
    summary="查询商品详情及关联数据",
)
def get_product_detail(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询商品基础信息及关联的售后、凭证和任务。"""

    # 1. 先确认商品属于当前登录用户
    product = _or_404(
        get_product(
            db=db,
            product_id=product_id,
            user_id=current_user.id,
        )
    )

    # 2. 查询商品关联的业务数据
    aftercare_records = list_product_aftercare_records(
        db,
        product_id,
        current_user.id,
    )

    credentials = list_product_credentials(
        db,
        product_id,
        current_user.id,
    )

    tasks = list_product_tasks(
        db,
        product_id,
        current_user.id,
    )

    # 3. 组装聚合响应
    return {
        "id": product.id,
        "user_id": product.user_id,
        "name": product.name,
        "brand": product.brand,
        "model": product.model,
        "category": product.category,
        "purchase_price": product.purchase_price,
        "purchase_date": product.purchase_date,
        "purchase_channel": product.purchase_channel,
        "description": product.description,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "aftercare_records": aftercare_records,
        "credentials": credentials,
        "tasks": tasks,
    }


@router.post(
    "/extract-image",
    summary="AI 识别商品图片",
)
async def extract_product_image(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """
    上传商品照片、购物截图或小票，
    调用视觉模型提取商品候选信息。

    注意：
    1. 必须登录才能使用。
    2. 图片大小不能超过 10MB。
    3. 不保存正式商品记录。
    4. 图片不永久保存。
    5. 返回候选信息供用户确认。
    """

    try:
        # 1. 最多读取 10MB + 1 字节，识别超限文件。
        image_bytes = await file.read(MAX_FILE_SIZE + 1)

        # 2. 校验文件名、MIME、文件大小和文件内容
        file_storage.validate_file(
            filename=file.filename,
            content_type=file.content_type,
            content=image_bytes,
        )

        # 3. 图片识别不接受 PDF。
        if file.content_type not in {
            "image/jpeg",
            "image/png",
            "image/webp",
        }:
            raise HTTPException(
                status_code=400,
                detail="AI 识别暂时只支持 JPG、PNG、WEBP 图片",
            )

        # 4. 调用视觉模型提取商品信息
        extractor = ProductImageExtractor()
        # 同步 SDK 放入线程池执行，避免阻塞 FastAPI 事件循环。
        result = await run_in_threadpool(
            extractor.extract,
            image_bytes=image_bytes,
            content_type=file.content_type,
        )

        # 5. 返回候选数据，不执行数据库写入。
        return {
            "message": "商品图片识别成功，请核对识别结果",
            "data": result.model_dump(mode="json"),
        }

    except FileStorageError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc


    except ProductImageExtractionError as exc:
        # 上游模型限流时，向前端返回服务暂时不可用
        # 其他上游错误统一返回 502，避免暴露第三方 API 内部细节
        if exc.status_code == 429:
            http_status = 503
        elif exc.status_code == 504:
            http_status = 504
        else:
            http_status = 502
        raise HTTPException(
            status_code=http_status,
            detail=str(exc),
        ) from exc

    finally:
        await file.close()


@router.patch("/{product_id}", response_model=ProductResponse, summary="局部更新商品档案")
def update_product_api(
    product_id: int,
    data: ProductUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Product:
    product = _or_404(
        update_product(
            db=db,
            product_id=product_id,
            user_id=current_user.id,
            data=data
        )
    )
    db.commit()
    db.refresh(product)
    return product

@router.delete(
    "/{product_id}",
   status_code=status.HTTP_204_NO_CONTENT,
   summary="删除商品档案"
)
def delete_product_api(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete product only; retain aftercare, credentials and tasks as detached history."""
    try:
        if not delete_product(db=db, product_id=product_id, user_id=current_user.id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="商品不存在",
            )
        db.commit()
    except Exception:
        db.rollback()
        raise
