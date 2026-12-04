from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.core.security import validate_password_policy


# user请求与响应类型
class RegisterRequest(BaseModel):
    """用户注册请求"""
    username:str=Field(
        min_length=3,
        max_length=50,
        description="用户名"
    )
    password:str=Field(
        min_length=12,
        max_length=128,
        description="至少12位，并包含四类字符中的至少三类"
    )

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        validate_password_policy(value)
        return value

class LoginRequest(BaseModel):
    """用户登录请求"""
    username:str=Field(min_length=3,max_length=50)
    password:str=Field(min_length=1,max_length=128)

class UserPublic(BaseModel):
    """对外返回用户信息，不包含密码哈希"""
    id:int
    username:str
    nickname:str | None=None
    email:str | None=None
    is_active:bool
    created_at:datetime
    avatar_url:str | None=None

    model_config = {"from_attributes":True}

class TokenResponse(BaseModel):
    """登录成功后返回的Token信息"""
    access_token:str
    token_type:str="bearer"
    expires_in:int
