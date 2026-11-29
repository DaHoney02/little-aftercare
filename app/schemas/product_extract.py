"""定义AI识别结果结构"""
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

# 限定 missing_fields 只能填写这些字段名称，
# 避免模型返回不存在的字段。
ProductFieldName = Literal[
    "name",
    "brand",
    "model",
    "category",
    "purchase_price",
    "purchase_date",
    "purchase_channel",
    "description",
]
class ProductImageExtractResult(BaseModel):
    """商品图片AI识别结果
    用户确认时，再使用ProductCreate进行正式校验
    """
    name:str | None=Field(
        default=None,
        max_length=200,
        description="商品名称"
    )
    brand: str | None = Field(
        default=None,
        max_length=100,
        description="商品品牌",
    )

    model: str | None = Field(
        default=None,
        max_length=100,
        description="商品型号",
    )

    category: str | None = Field(
        default=None,
        max_length=100,
        description="商品分类",
    )

    purchase_price: Decimal | None = Field(
        default=None,
        ge=0,
        description="购买价格",
    )

    purchase_date: date | None = Field(
        default=None,
        description="购买日期",
    )

    purchase_channel: str | None = Field(
        default=None,
        max_length=100,
        description="购买平台或渠道",
    )
    description: str | None = Field(
        default=None,
        max_length=1000,
        description="商品描述或图片中识别到的补充信息",
    )

    missing_fields: list[ProductFieldName] = Field(
        default_factory=list,
        description="图片中无法识别的字段名称",
    )


