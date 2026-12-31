from typing import List, Dict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import SystemSetting, User
from app.schemas import SettingResponse, SettingsBatchUpdate
from app.auth import require_admin

router = APIRouter(prefix="/api/settings", tags=["System Settings & Rates"])

@router.get("", response_model=List[SettingResponse])
def get_all_settings(db: Session = Depends(get_db)):
    return db.query(SystemSetting).order_by(SystemSetting.key).all()

@router.put("")
def update_settings(
    req: SettingsBatchUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    for key, val in req.settings.items():
        setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if setting:
            setting.value = str(val)
        else:
            db.add(SystemSetting(key=key, value=str(val), description=key.replace("_", " ").title()))

    db.commit()
    return {"message": "Settings updated successfully."}

