import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import CCTVCamera, SecurityLog, User, utc_now
from app.schemas import (
    CameraCreate, CameraUpdate, CameraResponse,
    SecurityLogCreate, SecurityLogResponse
)
from app.auth import require_admin

router = APIRouter(prefix="/api/security", tags=["CCTV & Security"])

def _format_security_log(l: SecurityLog) -> SecurityLogResponse:
    return SecurityLogResponse(
        id=l.id,
        camera_id=l.camera_id,
        camera_code=l.camera.camera_code if l.camera else "Facility Center",
        event_type=l.event_type,
        details=l.details,
        severity=l.severity,
        timestamp=l.timestamp
    )

@router.get("/cameras", response_model=List[CameraResponse])
def list_cameras(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return db.query(CCTVCamera).order_by(CCTVCamera.floor, CCTVCamera.camera_code).all()

@router.post("/cameras", response_model=CameraResponse)
def add_camera(
    req: CameraCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    code = req.camera_code.strip().upper()
    if db.query(CCTVCamera).filter(CCTVCamera.camera_code == code).first():
        raise HTTPException(status_code=400, detail="Camera code already registered")

    cam = CCTVCamera(
        camera_code=code,
        location=req.location,
        floor=req.floor,
        coverage_area=req.coverage_area,
        status=req.status,
        ip_address=req.ip_address,
        last_heartbeat=utc_now()
    )
    db.add(cam)
    db.commit()
    db.refresh(cam)
    return cam

@router.put("/cameras/{camera_id}", response_model=CameraResponse)
def update_camera(
    camera_id: int,
    req: CameraUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    cam = db.query(CCTVCamera).filter(CCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")

    if req.location is not None:
        cam.location = req.location
    if req.floor is not None:
        cam.floor = req.floor
    if req.coverage_area is not None:
        cam.coverage_area = req.coverage_area
    if req.status is not None:
        cam.status = req.status
    if req.ip_address is not None:
        cam.ip_address = req.ip_address

    cam.last_heartbeat = utc_now()
    db.commit()
    db.refresh(cam)
    return cam

@router.delete("/cameras/{camera_id}")
def delete_camera(
    camera_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    cam = db.query(CCTVCamera).filter(CCTVCamera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    db.delete(cam)
    db.commit()
    return {"message": "Camera record deleted"}

@router.get("/logs", response_model=List[SecurityLogResponse])
def get_security_logs(
    severity: Optional[str] = None,
    limit: int = 50,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(SecurityLog)
    if severity:
        query = query.filter(SecurityLog.severity == severity)
    logs = query.order_by(SecurityLog.timestamp.desc()).limit(limit).all()
    return [_format_security_log(l) for l in logs]

@router.post("/logs", response_model=SecurityLogResponse)
def create_security_log(
    req: SecurityLogCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    log = SecurityLog(
        camera_id=req.camera_id,
        event_type=req.event_type,
        details=req.details,
        severity=req.severity,
        timestamp=utc_now()
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return _format_security_log(log)
