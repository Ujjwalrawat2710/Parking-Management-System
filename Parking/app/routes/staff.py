import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import StaffMember, StaffDutyLog, User, utc_now
from app.schemas import (
    StaffCreate, StaffUpdate, StaffResponse,
    DutyCheckInRequest, DutyCheckOutRequest, StaffDutyLogResponse
)
from app.auth import require_admin

router = APIRouter(prefix="/api/staff", tags=["Guard & Staff Duty Tracking"])

def _format_duty_log(dl: StaffDutyLog) -> StaffDutyLogResponse:
    return StaffDutyLogResponse(
        id=dl.id,
        staff_id=dl.staff_id,
        staff_name=dl.staff.name if dl.staff else "Unknown",
        duty_start=dl.duty_start,
        duty_end=dl.duty_end,
        shift_name=dl.shift_name,
        notes=dl.notes
    )

@router.get("", response_model=List[StaffResponse])
def list_staff(
    status: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(StaffMember)
    if status:
        query = query.filter(StaffMember.status == status)
    return query.order_by(StaffMember.name).all()

@router.post("", response_model=StaffResponse)
def add_staff(
    req: StaffCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    badge = req.badge_number.strip().upper()
    if db.query(StaffMember).filter(StaffMember.badge_number == badge).first():
        raise HTTPException(status_code=400, detail="Badge number already exists")

    staff = StaffMember(
        name=req.name,
        badge_number=badge,
        role=req.role,
        contact_number=req.contact_number,
        assigned_zone=req.assigned_zone,
        status=req.status
    )
    db.add(staff)
    db.commit()
    db.refresh(staff)
    return staff

@router.put("/{staff_id}", response_model=StaffResponse)
def update_staff(
    staff_id: int,
    req: StaffUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    staff = db.query(StaffMember).filter(StaffMember.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff member not found")

    if req.name is not None:
        staff.name = req.name
    if req.role is not None:
        staff.role = req.role
    if req.contact_number is not None:
        staff.contact_number = req.contact_number
    if req.assigned_zone is not None:
        staff.assigned_zone = req.assigned_zone
    if req.status is not None:
        staff.status = req.status

    db.commit()
    db.refresh(staff)
    return staff

@router.delete("/{staff_id}")
def delete_staff(
    staff_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    staff = db.query(StaffMember).filter(StaffMember.id == staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff member not found")
    db.delete(staff)
    db.commit()
    return {"message": "Staff member removed successfully"}

@router.post("/check-in", response_model=StaffDutyLogResponse)
def check_in_duty(
    req: DutyCheckInRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    staff = db.query(StaffMember).filter(StaffMember.id == req.staff_id).first()
    if not staff:
        raise HTTPException(status_code=404, detail="Staff member not found")

    # Check if there is already an active duty log
    active_log = db.query(StaffDutyLog).filter(
        StaffDutyLog.staff_id == req.staff_id,
        StaffDutyLog.duty_end.is_(None)
    ).first()
    if active_log:
        raise HTTPException(status_code=400, detail="Staff member already has an active duty shift.")

    now = utc_now()
    duty_log = StaffDutyLog(
        staff_id=staff.id,
        duty_start=now,
        shift_name=req.shift_name,
        notes=req.notes or "Check-in logged via admin terminal"
    )
    db.add(duty_log)
    staff.status = "On Duty"
    db.commit()
    db.refresh(duty_log)
    return _format_duty_log(duty_log)

@router.post("/duty-logs/{duty_log_id}/check-out", response_model=StaffDutyLogResponse)
def check_out_duty(
    duty_log_id: int,
    req: DutyCheckOutRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    duty_log = db.query(StaffDutyLog).filter(StaffDutyLog.id == duty_log_id).first()
    if not duty_log:
        raise HTTPException(status_code=404, detail="Duty log not found")

    if duty_log.duty_end:
        raise HTTPException(status_code=400, detail="Duty shift is already checked out.")

    now = utc_now()
    duty_log.duty_end = now
    if req.notes:
        duty_log.notes = f"{duty_log.notes} | Check-out notes: {req.notes}" if duty_log.notes else req.notes

    staff = db.query(StaffMember).filter(StaffMember.id == duty_log.staff_id).first()
    if staff:
        staff.status = "Off Duty"

    db.commit()
    db.refresh(duty_log)
    return _format_duty_log(duty_log)

@router.get("/duty-logs", response_model=List[StaffDutyLogResponse])
def get_duty_logs(
    limit: int = 50,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    logs = db.query(StaffDutyLog).order_by(StaffDutyLog.duty_start.desc()).limit(limit).all()
    return [_format_duty_log(dl) for dl in logs]

@router.get("/patrol-zones")
def get_patrol_zones_public(db: Session = Depends(get_db)):
    active_staff = db.query(StaffMember).filter(StaffMember.status == "On Duty").all()
    zones = list(set(s.assigned_zone for s in active_staff))
    return {
        "active_guards_count": len(active_staff),
        "actively_monitored_zones": zones,
        "facility_security_status": "Active Patrol 24/7"
    }
