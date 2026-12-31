import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import (
    EmergencyReport, SecurityLog, ParkingSlot, ParkingSession,
    AdvanceBooking, User, SystemSetting, utc_now
)
from app.schemas import EmergencyCreate, EmergencyUpdate, EmergencyResponse
from app.auth import require_admin, require_guard_or_admin, get_current_user_optional

router = APIRouter(prefix="/api/emergency", tags=["Safety & Emergency"])

def _get_setting_val(db: Session, key: str, default: str) -> str:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    return row.value if row and row.value else default

@router.get("/info")
def get_emergency_info(db: Session = Depends(get_db)):
    helpline = _get_setting_val(db, "emergency_helpline", "+91 1800 120 7275 / 112")
    medical = _get_setting_val(db, "medical_first_aid_contact", "Booth B1 - First Aid Post (Call 108 / Ext. 402)")
    announcement = _get_setting_val(db, "announcement", "Drive safely within speed limits.")
    erss = _get_setting_val(db, "emergency_national_erss", "112")
    police = _get_setting_val(db, "emergency_police_number", "100 / 112")
    ambulance = _get_setting_val(db, "emergency_ambulance_number", "108 / 102")
    fire = _get_setting_val(db, "emergency_fire_number", "101")
    highway = _get_setting_val(db, "emergency_highway_helpline", "1033")

    return {
        "facility_helpline": helpline,
        "first_aid_post": medical,
        "facility_announcement": announcement,
        "official_indian_contacts": {
            "national_erss": erss,
            "police": police,
            "ambulance": ambulance,
            "fire_brigade": fire,
            "highway_helpline": highway,
        },
        "emergency_services_notice": (
            f"NOTICE: Submitting a report alerts the on-site security desk and patrol staff. "
            f"Official Indian Emergency Contacts: National ERSS ({erss}), Police ({police}), "
            f"Ambulance ({ambulance}), Fire Brigade ({fire}), Highway Helpline ({highway})."
        ),
        "guidelines": [
            "Keep vehicle lanes clear of obstruction at all times.",
            "In case of a collision or scratch, take clear photos and alert on-duty security immediately.",
            "Fire extinguishers are mounted at every stairwell pillar on all floors.",
            "Automated External Defibrillators (AED) are located at Central Security Booth B1."
        ]
    }

@router.get("/reserved-slots")
def get_emergency_reserved_slots(
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    """Return dedicated emergency reserved slots with active vehicle / booking details."""
    slots = db.query(ParkingSlot).filter(
        ParkingSlot.is_emergency_only == True,
        ParkingSlot.is_active == True
    ).order_by(ParkingSlot.slot_number).all()

    result = []
    for sl in slots:
        active_session = db.query(ParkingSession).filter(
            ParkingSession.slot_id == sl.id,
            ParkingSession.status == "Active"
        ).first()
        active_booking = db.query(AdvanceBooking).filter(
            AdvanceBooking.slot_id == sl.id,
            AdvanceBooking.status.in_(["Pending", "Confirmed"]),
            AdvanceBooking.end_time >= utc_now()
        ).order_by(AdvanceBooking.start_time.asc()).first()

        result.append({
            "id": sl.id,
            "slot_number": sl.slot_number,
            "floor": sl.floor,
            "status": sl.status,
            "emergency_service_type": sl.emergency_service_type or "Authorized Emergency",
            "active_vehicle_plate": active_session.plate_number if active_session else None,
            "active_coupon_id": active_session.coupon_id if active_session else None,
            "active_service": active_session.emergency_service_type if active_session else None,
            "active_booking_code": active_booking.booking_code if active_booking else None,
            "active_booking_plate": active_booking.plate_number if active_booking else None,
            "active_booking_auth": active_booking.authorization_code if active_booking else None,
        })
    return result

@router.get("/my", response_model=List[EmergencyResponse])
def get_my_emergencies(
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    if not current_user:
        return []
    return db.query(EmergencyReport).filter(
        EmergencyReport.user_id == current_user.id
    ).order_by(EmergencyReport.created_at.desc()).all()

@router.post("/request", response_model=EmergencyResponse)
def submit_emergency_request(
    req: EmergencyCreate,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db)
):
    report = EmergencyReport(
        user_id=current_user.id if current_user else None,
        reporter_name=req.reporter_name,
        reporter_phone=req.reporter_phone,
        report_type=req.report_type,
        location=req.location,
        vehicle_plate=req.vehicle_plate.strip().upper() if req.vehicle_plate else None,
        description=req.description,
        status="Reported",
        created_at=utc_now()
    )
    db.add(report)

    # Automatically generate security event log
    severity = "Critical" if "Medical" in req.report_type or "Fire" in req.report_type else "Warning"
    db.add(SecurityLog(
        event_type="Emergency Triggered",
        details=f"[{req.report_type}] reported at {req.location} by {req.reporter_name} ({req.reporter_phone}). Desc: {req.description[:120]}",
        severity=severity,
        timestamp=utc_now()
    ))

    db.commit()
    db.refresh(report)
    return report

@router.get("/all", response_model=List[EmergencyResponse])
def get_all_emergencies(
    status: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(EmergencyReport)
    if status:
        query = query.filter(EmergencyReport.status == status)
    return query.order_by(EmergencyReport.created_at.desc()).all()

@router.put("/{report_id}", response_model=EmergencyResponse)
def update_emergency_status(
    report_id: int,
    req: EmergencyUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    report = db.query(EmergencyReport).filter(EmergencyReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Emergency report not found")

    report.status = req.status
    if req.response_notes:
        timestamp_str = utc_now().strftime("%Y-%m-%d %H:%M UTC")
        update_note = f"[{timestamp_str} by {admin.full_name}]: {req.response_notes}"
        report.response_notes = f"{report.response_notes}\n{update_note}" if report.response_notes else update_note

    if req.status == "Resolved" and not report.resolved_at:
        report.resolved_at = utc_now()

    db.commit()
    db.refresh(report)
    return report
