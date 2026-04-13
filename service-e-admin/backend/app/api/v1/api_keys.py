"""
Service E Backend - API Key 관리 API
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from common.models import APIKey, APIKeyType, User
from common.utils.crypto import encrypt_value, decrypt_value, mask_key
from common.utils.logger import get_logger

logger = get_logger("vnd-admin-api.api.api_keys")
router = APIRouter()


class APIKeyCreate(BaseModel):
    name: str
    key_type: APIKeyType
    value: str
    extra_config: Optional[str] = None


class APIKeyResponse(BaseModel):
    id: int
    name: str
    key_type: APIKeyType
    masked_value: str
    extra_config: Optional[str]
    is_active: bool
    last_used_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


@router.get("", response_model=List[APIKeyResponse])
async def list_api_keys(
    key_type: Optional[APIKeyType] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """API Key 목록 조회 (마스킹)"""
    query = db.query(APIKey)
    if key_type:
        query = query.filter(APIKey.key_type == key_type)
    keys = query.order_by(APIKey.created_at.desc()).all()

    result = []
    for key in keys:
        try:
            plain = decrypt_value(key.encrypted_value)
            masked = mask_key(plain)
        except Exception:
            masked = "****"
        result.append(APIKeyResponse(
            id=key.id,
            name=key.name,
            key_type=key.key_type,
            masked_value=masked,
            extra_config=key.extra_config,
            is_active=key.is_active,
            last_used_at=key.last_used_at,
            created_at=key.created_at,
        ))
    return result


@router.post("", response_model=APIKeyResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    data: APIKeyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """API Key 등록"""
    encrypted = encrypt_value(data.value)
    key = APIKey(
        name=data.name,
        key_type=data.key_type,
        encrypted_value=encrypted,
        extra_config=data.extra_config,
        created_by=current_user.id,
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    masked = mask_key(data.value)
    return APIKeyResponse(
        id=key.id, name=key.name, key_type=key.key_type,
        masked_value=masked, extra_config=key.extra_config,
        is_active=key.is_active, last_used_at=key.last_used_at,
        created_at=key.created_at,
    )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    key_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """API Key 삭제"""
    key = db.query(APIKey).filter(APIKey.id == key_id).first()
    if not key:
        raise HTTPException(status_code=404, detail="API Key를 찾을 수 없습니다.")
    db.delete(key)
    db.commit()
