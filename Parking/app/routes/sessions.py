import datetime
import math
import re
import secrets
from typing import List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import (
    ParkingSession, ParkingSlot, Vehicle, AdvanceBooking,
    Payment, User, SystemSetting, SecurityLog,
    GuardActivityLog, TrafficQueueItem, utc_now
)
from app.schemas import (
    SessionCheckIn, SessionCheckOut, ExitVerifyRequest,
    SessionVerifyAction, SessionResponse
)
from app.auth import require_admin, require_guard_or_admin, require_user
from app.plate_validator import (
    normalize_plate as _normalize_plate,
    validate_indian_plate as _validate_plate_number,
    UNREADABLE_PLATE_TOKENS,
)

router = APIRouter(prefix="/api/sessions", tags=["Parking Sessions & Entry/Exit"])

def _find_registered_vehicle_by_plate(db: Session, plate: str) -> Optional[Vehicle]:
    norm = _normalize_plate(plate)
    if not norm:
        return None
    for v in db.query(Vehicle).all():
        if _normalize_plate(v.plate_number) == norm:
            return v
    return None

def _find_active_session_by_plate(db: Session, plate: str, exclude_id: Optional[int] = None) -> Optional[ParkingSession]:
    norm = _normalize_plate(plate)
    if not norm:
        return None
    for s in db.query(ParkingSession).filter(ParkingSession.status == "Active").all():
        if exclude_id and s.id == exclude_id:
            continue
        if _normalize_plate(s.plate_number) == norm:
            return s
    return None

def _find_pending_verification_by_plate(db: Session, plate: str, exclude_id: Optional[int] = None) -> Optional[ParkingSession]:
    norm = _normalize_plate(plate)
    if not norm:
        return None
    for s in db.query(ParkingSession).filter(
        ParkingSession.status == "Verification Required",
        ParkingSession.in_side_verification == True
    ).all():
        if exclude_id and s.id == exclude_id:
            continue
        if _normalize_plate(s.plate_number) == norm:
            return s
    return None

def _generate_unique_coupon_id(db: Session, now: datetime.datetime) -> str:
    for _ in range(10):
        candidate = f"CPN-{now.strftime('%y%m%d')}-{secrets.token_hex(3).upper()}"
        if not db.query(ParkingSession.id).filter(ParkingSession.coupon_id == candidate).first():
            return candidate
    return f"CPN-{now.strftime('%y%m%d%H%M%S')}-{secrets.token_hex(2).upper()}"

def _log_security_event(db: Session, event_type: str, details: str, severity: str = "Info"):
    db.add(SecurityLog(
        event_type=event_type,
        details=details,
        severity=severity,
        timestamp=utc_now()
    ))

def _current_traffic_status(db: Session) -> str:
    entry_q = db.query(TrafficQueueItem).filter(TrafficQueueItem.lane == "Entry", TrafficQueueItem.status == "Waiting").count()
    exit_q = db.query(TrafficQueueItem).filter(TrafficQueueItem.lane == "Exit", TrafficQueueItem.status == "Waiting").count()
    if entry_q >= 3 or exit_q >= 3:
        return "Heavy Congestion"
    if entry_q >= 2 or exit_q >= 2:
        return "Moderate"
    return "Normal"

def _log_guard_activity(
    db: Session,
    user: User,
    action_type: str,
    lane: str,
    plate_number: Optional[str],
    coupon_id: Optional[str],
    slot_number: Optional[str],
    details: str
):
    db.add(GuardActivityLog(
        guard_user_id=user.id,
        guard_name=f"{user.full_name} ({user.role})",
        action_type=action_type,
        lane=lane,
        plate_number=plate_number,
        coupon_id=coupon_id,
        slot_number=slot_number,
        traffic_status=_current_traffic_status(db),
        details=details,
        created_at=utc_now()
    ))

def _advance_queue_for_plate(db: Session, lane: str, plate: str, new_status: str, user: User):
    norm = _normalize_plate(plate)
    if not norm:
        return
    waiting = db.query(TrafficQueueItem).filter(
        TrafficQueueItem.lane == lane,
        TrafficQueueItem.status == "Waiting"
    ).all()
    for item in waiting:
        if _normalize_plate(item.plate_number) == norm:
            item.status = new_status
            item.handled_by = f"{user.full_name} ({user.role})"
            item.updated_at = utc_now()

def _restore_slot_availability(db: Session, slot_id: int, ref_time: datetime.datetime):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        return
    near_booking = db.query(AdvanceBooking).filter(
        AdvanceBooking.slot_id == slot.id,
        AdvanceBooking.status.in_(["Pending", "Confirmed"]),
        AdvanceBooking.start_time <= ref_time + datetime.timedelta(hours=1),
        AdvanceBooking.end_time >= ref_time
    ).first()
    slot.status = "Reserved" if near_booking else "Available"

def _get_setting_float(db: Session, key: str, default: float) -> float:
    s = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if s:
        try:
            return float(s.value)
        except ValueError:
            return default
    return default

def _finalize_checkout(
    db: Session,
    session: ParkingSession,
    payment_method: str,
    exit_notes: Optional[str],
    exit_time: datetime.datetime
):
    duration_delta = exit_time - session.entry_time
    total_seconds = max(0.0, duration_delta.total_seconds())
    duration_minutes = max(1, int(total_seconds / 60))

    # Grace period check
    grace_period_mins = int(_get_setting_float(db, "rate_grace_period_mins", 15.0))
    if duration_minutes <= grace_period_mins:
        total_amount = 0.0
    else:
        billed_hours = math.ceil(duration_minutes / 60.0)
        total_amount = round(billed_hours * session.hourly_rate, 2)

    session.exit_time = exit_time
    session.duration_minutes = duration_minutes
    session.total_amount = total_amount
    session.status = "Completed"
    session.payment_status = "Paid" if total_amount > 0 else "Free"

    if exit_notes:
        session.notes = (session.notes or "") + f" [Exit Notes: {exit_notes}]"

    if session.user_id is None:
        reg_v = _find_registered_vehicle_by_plate(db, session.plate_number)
        if reg_v:
            session.user_id = reg_v.user_id
            session.vehicle_id = session.vehicle_id or reg_v.id

    _restore_slot_availability(db, session.slot_id, exit_time)

    # Automatically create Payment transaction if amount > 0
    if total_amount > 0:
        tx_code = f"TXN-PS-{session.id}-{secrets.token_hex(3).upper()}"
        payment = Payment(
            transaction_id=tx_code,
            user_id=session.user_id,
            session_id=session.id,
            amount=total_amount,
            payment_method=payment_method,
            payment_status="Paid",
            payment_type="Parking",
            paid_at=exit_time,
            notes=f"Checkout payment for vehicle {session.plate_number} (Coupon: {session.coupon_id or session.session_code})"
        )
        db.add(payment)

def _format_session_response(s: ParkingSession) -> SessionResponse:
    return SessionResponse(
        id=s.id,
        session_code=s.session_code,
        coupon_id=s.coupon_id,
        slot_id=s.slot_id,
        user_id=s.user_id,
        vehicle_id=s.vehicle_id,
        booking_id=s.booking_id,
        plate_number=s.plate_number,
        exit_plate_number=s.exit_plate_number,
        vehicle_type=s.vehicle_type,
        entry_time=s.entry_time,
        exit_time=s.exit_time,
        duration_minutes=s.duration_minutes or 0,
        hourly_rate=s.hourly_rate if s.hourly_rate is not None else 20.0,
        total_amount=s.total_amount if s.total_amount is not None else 0.0,
        status=s.status or "Active",
        payment_status=s.payment_status or "Unpaid",
        verification_status=s.verification_status or ("Verification Required" if s.in_side_verification else "Pending"),
        verification_stage=s.verification_stage,
        verification_area=s.verification_area,
        in_side_verification=bool(s.in_side_verification),
        verification_reason=s.verification_reason,
        verified_by=s.verified_by,
        verified_at=s.verified_at,
        verification_notes=s.verification_notes,
        entry_guard_name=s.entry_guard_name,
        exit_guard_name=s.exit_guard_name,
        is_emergency=bool(s.is_emergency),
        emergency_service_type=s.emergency_service_type,
        priority_level=s.priority_level or "Normal",
        notes=s.notes,
        slot_number=s.slot.slot_number if s.slot else "Unknown",
        slot_floor=s.slot.floor if s.slot else "Unknown"
    )

@router.get("/my", response_model=List[SessionResponse])
def get_my_sessions(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    my_vehicles = db.query(Vehicle).filter(Vehicle.user_id == current_user.id).all()
    my_plates = {_normalize_plate(v.plate_number) for v in my_vehicles if _normalize_plate(v.plate_number)}

    all_candidate_sessions = db.query(ParkingSession).order_by(ParkingSession.entry_time.desc()).all()
    visible_sessions = [
        s for s in all_candidate_sessions
        if s.user_id == current_user.id
        or (s.user_id is None and _normalize_plate(s.plate_number) in my_plates)
    ]
    return [_format_session_response(s) for s in visible_sessions]

@router.get("/all", response_model=List[SessionResponse])
def get_all_sessions(
    status: Optional[str] = None,
    verification_status: Optional[str] = None,
    search: Optional[str] = None,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    query = db.query(ParkingSession)
    if status:
        query = query.filter(ParkingSession.status == status)
    if verification_status:
        query = query.filter(ParkingSession.verification_status == verification_status)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            or_(
                ParkingSession.plate_number.ilike(search_fmt),
                ParkingSession.session_code.ilike(search_fmt),
                ParkingSession.coupon_id.ilike(search_fmt)
            )
        )
    sessions = query.order_by(ParkingSession.entry_time.desc()).all()
    return [_format_session_response(s) for s in sessions]

@router.get("/verification-queue", response_model=List[SessionResponse])
def get_verification_queue(
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    """Return all vehicles currently directed to the Side Verification Area."""
    sessions = db.query(ParkingSession).filter(
        ParkingSession.status == "Verification Required",
        ParkingSession.in_side_verification == True
    ).order_by(ParkingSession.entry_time.desc()).all()
    return [_format_session_response(s) for s in sessions]

@router.get("/by-coupon/{coupon_id}", response_model=SessionResponse)
def get_session_by_coupon(
    coupon_id: str,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    c_id = coupon_id.strip().upper()
    s = db.query(ParkingSession).filter(ParkingSession.coupon_id == c_id).first()
    if not s:
        raise HTTPException(status_code=404, detail=f"Parking coupon '{c_id}' not found.")
    return _format_session_response(s)

@router.get("/{session_id}", response_model=SessionResponse)
def get_session(
    session_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    s = db.query(ParkingSession).filter(ParkingSession.id == session_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Parking session not found")
    if current_user.role not in ("ADMIN", "GUARD") and s.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to view this parking session.")
    return _format_session_response(s)

@router.post("/check-in", response_model=SessionResponse)
def check_in_vehicle(
    req: SessionCheckIn,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    plate = (req.plate_number or "").strip().upper()
    now = utc_now()

    # Verify slot
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == req.slot_id).first()
    if not slot or not slot.is_active:
        raise HTTPException(status_code=404, detail="Selected parking slot is invalid or inactive.")

    if slot.status == "Occupied":
        raise HTTPException(status_code=400, detail=f"Slot {slot.slot_number} is already occupied.")
    if slot.status == "Maintenance":
        raise HTTPException(status_code=400, detail=f"Slot {slot.slot_number} is currently under maintenance.")

    # Resolve booking & emergency priority checks
    booking_rec = None
    if req.booking_id:
        booking_rec = db.query(AdvanceBooking).filter(AdvanceBooking.id == req.booking_id).first()
        if not booking_rec:
            raise HTTPException(status_code=404, detail="Advance booking not found.")
        if booking_rec.status not in ("Confirmed", "Pending"):
            raise HTTPException(status_code=400, detail=f"Booking {booking_rec.booking_code} is {booking_rec.status}.")
        if booking_rec.slot_id != slot.id:
            raise HTTPException(
                status_code=400,
                detail=f"Booking {booking_rec.booking_code} is assigned to slot ID {booking_rec.slot_id}, not {slot.slot_number}."
            )

    is_emergency = bool(req.is_emergency or (booking_rec and booking_rec.is_emergency))
    emergency_service = (
        (req.emergency_service_type or "").strip()
        or (booking_rec.emergency_service_type if booking_rec else None)
        or (slot.emergency_service_type if is_emergency else None)
    )

    # Protect dedicated Emergency Reserved Slots from ordinary vehicles
    if slot.is_emergency_only and not is_emergency:
        raise HTTPException(
            status_code=403,
            detail=f"Slot {slot.slot_number} is reserved exclusively for authorized emergency vehicles ({slot.emergency_service_type or 'Police / Ambulance / Fire Brigade'})."
        )

    # Advance Booking Priority check for Reserved slots or active near-term bookings
    if not booking_rec:
        near_booking = db.query(AdvanceBooking).filter(
            AdvanceBooking.slot_id == slot.id,
            AdvanceBooking.status.in_(["Pending", "Confirmed"]),
            AdvanceBooking.start_time <= now + datetime.timedelta(hours=1),
            AdvanceBooking.end_time >= now
        ).order_by(AdvanceBooking.is_emergency.desc(), AdvanceBooking.start_time.asc()).first()

        if near_booking:
            if _normalize_plate(near_booking.plate_number) == _normalize_plate(plate):
                booking_rec = near_booking
                if near_booking.is_emergency:
                    is_emergency = True
                    emergency_service = emergency_service or near_booking.emergency_service_type
            elif not is_emergency:
                raise HTTPException(
                    status_code=400,
                    detail=f"Slot {slot.slot_number} is reserved for confirmed advance booking {near_booking.booking_code} ({near_booking.plate_number})."
                )
        elif slot.status == "Reserved" and not is_emergency:
            raise HTTPException(
                status_code=400,
                detail=f"Slot {slot.slot_number} is currently reserved for an advance booking."
            )

    # Prevent duplicate active sessions or multiple pending verification records for the same vehicle
    if plate and plate not in UNREADABLE_PLATE_TOKENS and _normalize_plate(plate) not in UNREADABLE_PLATE_TOKENS:
        active_vehicle = _find_active_session_by_plate(db, plate)
        if active_vehicle:
            raise HTTPException(
                status_code=400,
                detail=f"Vehicle {plate} already has an active parking session (Coupon: {active_vehicle.coupon_id}, Slot: {active_vehicle.slot.slot_number}). Duplicate entry is not allowed."
            )
        pending_ver = _find_pending_verification_by_plate(db, plate)
        if pending_ver:
            raise HTTPException(
                status_code=400,
                detail=f"Vehicle {plate} already has a pending verification record (Coupon: {pending_ver.coupon_id}) in the Side Verification Area."
            )

    # Validate Indian number plate and match against recorded vehicle/booking details
    reg_vehicle = None
    if req.plate_unreadable:
        is_valid_plate = False
        plate_reason = "Number plate marked unreadable or damaged at entry gate."
    else:
        is_valid_plate, plate_reason = _validate_plate_number(plate)

    if is_valid_plate and booking_rec:
        if _normalize_plate(booking_rec.plate_number) != _normalize_plate(plate):
            is_valid_plate = False
            plate_reason = (
                f"Number plate '{plate}' does not match advance booking "
                f"record '{booking_rec.plate_number}'."
            )

    if is_valid_plate and req.vehicle_id:
        veh_by_id = db.query(Vehicle).filter(Vehicle.id == req.vehicle_id).first()
        if veh_by_id:
            reg_vehicle = veh_by_id
            if _normalize_plate(veh_by_id.plate_number) != _normalize_plate(plate):
                is_valid_plate = False
                plate_reason = (
                    f"Number plate '{plate}' does not match registered vehicle "
                    f"record '{veh_by_id.plate_number}'."
                )

    if is_valid_plate and not is_emergency:
        if not reg_vehicle:
            reg_vehicle = _find_registered_vehicle_by_plate(db, plate)
        if reg_vehicle and reg_vehicle.vehicle_type.lower() != req.vehicle_type.lower():
            is_valid_plate = False
            plate_reason = (
                f"Vehicle type '{req.vehicle_type}' does not match recorded "
                f"vehicle details ('{reg_vehicle.vehicle_type}') for plate '{plate}'."
            )

    # Determine hourly rate
    if is_emergency and slot.is_emergency_only:
        hourly_rate = 0.0
    elif slot.hourly_rate is not None:
        hourly_rate = slot.hourly_rate
    else:
        v_type = req.vehicle_type.lower()
        if v_type == "bike":
            hourly_rate = _get_setting_float(db, "rate_bike_hourly", 10.0)
        elif v_type == "ev":
            hourly_rate = _get_setting_float(db, "rate_ev_hourly", 25.0)
        elif v_type == "truck":
            hourly_rate = _get_setting_float(db, "rate_truck_hourly", 40.0)
        else:
            hourly_rate = _get_setting_float(db, "rate_car_hourly", 20.0)

    session_code = f"PS-{now.strftime('%y%m%d%H%M')}-{secrets.token_hex(2).upper()}"
    coupon_id = _generate_unique_coupon_id(db, now)
    guard_label = f"{admin.full_name} ({admin.role})"
    priority_level = "Critical Emergency" if is_emergency else "Normal"

    if is_valid_plate:
        # Determine user/vehicle link if registered or booked
        user_id = req.user_id or (booking_rec.user_id if booking_rec else None)
        vehicle_id = req.vehicle_id or (booking_rec.vehicle_id if booking_rec else None)
        if not reg_vehicle:
            reg_vehicle = _find_registered_vehicle_by_plate(db, plate)
        if reg_vehicle:
            vehicle_id = vehicle_id or reg_vehicle.id
            user_id = user_id or reg_vehicle.user_id

        session = ParkingSession(
            session_code=session_code,
            coupon_id=coupon_id,
            slot_id=slot.id,
            user_id=user_id,
            vehicle_id=vehicle_id,
            booking_id=booking_rec.id if booking_rec else req.booking_id,
            plate_number=plate,
            vehicle_type=req.vehicle_type,
            entry_time=now,
            hourly_rate=hourly_rate,
            status="Active",
            payment_status="Unpaid",
            verification_status="Verified",
            verification_stage="Entry",
            in_side_verification=False,
            entry_guard_name=guard_label,
            is_emergency=is_emergency,
            emergency_service_type=emergency_service,
            priority_level=priority_level,
            notes=req.notes
        )
        db.add(session)

        # Update slot status
        slot.status = "Occupied"

        # If linked to a booking, mark it completed
        if booking_rec:
            booking_rec.status = "Completed"

        _advance_queue_for_plate(db, "Entry", plate, "Cleared", admin)
        _log_guard_activity(
            db, admin, "Vehicle Entry", "Entry Lane",
            plate, coupon_id, slot.slot_number,
            f"Checked in {'EMERGENCY (' + (emergency_service or 'Authorized') + ') ' if is_emergency else ''}{req.vehicle_type} '{plate}' to slot {slot.slot_number} with coupon {coupon_id}."
        )
    else:
        # Invalid/unreadable/mismatched plate: generate coupon, mark Verification Required,
        # direct to Side Verification Area, and keep slot & main entry lane unblocked.
        display_plate = plate if plate else "UNREADABLE"
        session = ParkingSession(
            session_code=session_code,
            coupon_id=coupon_id,
            slot_id=slot.id,
            user_id=req.user_id or (booking_rec.user_id if booking_rec else None),
            vehicle_id=req.vehicle_id,
            booking_id=booking_rec.id if booking_rec else req.booking_id,
            plate_number=display_plate,
            vehicle_type=req.vehicle_type,
            entry_time=now,
            hourly_rate=hourly_rate,
            status="Verification Required",
            payment_status="Unpaid",
            verification_status="Verification Required",
            verification_stage="Entry",
            verification_area="Side Verification Area - Entry Gate",
            in_side_verification=True,
            verification_reason=plate_reason,
            entry_guard_name=guard_label,
            is_emergency=is_emergency,
            emergency_service_type=emergency_service,
            priority_level=priority_level,
            notes=req.notes
        )
        db.add(session)
        _advance_queue_for_plate(db, "Entry", display_plate, "Diverted to Side Area", admin)
        _log_security_event(
            db,
            event_type="Entry Verification Required",
            details=f"Coupon {coupon_id} ({display_plate}): {plate_reason} Directed to Side Verification Area - Entry Gate; main lane & slot {slot.slot_number} kept clear.",
            severity="Warning"
        )
        _log_guard_activity(
            db, admin, "Side Area Routing", "Side Verification Area",
            display_plate, coupon_id, slot.slot_number,
            f"Entry verification required ({plate_reason}). Routed to side verification area; main entry lane kept clear."
        )

    db.commit()
    db.refresh(session)
    return _format_session_response(session)

def _process_exit_verification(
    db: Session,
    session: ParkingSession,
    operator: User,
    coupon_id: Optional[str],
    exit_plate_number: Optional[str],
    slot_number: Optional[str],
    plate_unreadable: bool,
    payment_method: str,
    notes: Optional[str]
) -> ParkingSession:
    exit_time = utc_now()
    entered_coupon = (coupon_id or "").strip().upper()
    entered_plate = (exit_plate_number or "").strip().upper()
    entered_slot = (slot_number or "").strip().upper()
    assigned_slot = (session.slot.slot_number if session.slot else "").upper()
    guard_label = f"{operator.full_name} ({operator.role})"

    failure_reason = None
    expected_coupon = (session.coupon_id or "").upper()

    if expected_coupon and entered_coupon != expected_coupon:
        failure_reason = (
            f"Coupon ID mismatch: entered '{entered_coupon or 'MISSING'}' "
            f"does not match entry coupon '{expected_coupon}'."
        )
    elif plate_unreadable:
        failure_reason = "Exit number plate marked unreadable or damaged."
    else:
        is_valid_plate, plate_reason = _validate_plate_number(entered_plate)
        if not is_valid_plate:
            failure_reason = plate_reason
        elif _normalize_plate(entered_plate) != _normalize_plate(session.plate_number):
            failure_reason = (
                f"Number plate mismatch: exit plate '{entered_plate}' "
                f"does not match entry record '{session.plate_number}'."
            )
        elif entered_slot and assigned_slot and entered_slot != assigned_slot:
            failure_reason = (
                f"Assigned slot mismatch: entered slot '{entered_slot}' "
                f"does not match allocated slot '{assigned_slot}'."
            )

    if failure_reason is None:
        session.exit_plate_number = entered_plate
        session.verification_status = "Verified"
        session.verification_stage = "Exit"
        session.in_side_verification = False
        session.verification_area = None
        session.exit_guard_name = guard_label
        _finalize_checkout(db, session, payment_method, notes, exit_time)
        _advance_queue_for_plate(db, "Exit", session.plate_number, "Cleared", operator)
        _log_guard_activity(
            db, operator, "Vehicle Exit", "Exit Lane",
            session.plate_number, session.coupon_id, assigned_slot,
            f"Verified coupon {session.coupon_id}, plate '{session.plate_number}', slot {assigned_slot}. Checkout completed (Fee: ₹{session.total_amount:.2f}); slot set to Available."
        )
    else:
        # Mark Verification Required & direct to Side Verification Area so exit lane & slot stay clear
        session.exit_plate_number = entered_plate if entered_plate else "UNREADABLE"
        session.status = "Verification Required"
        session.verification_status = "Verification Required"
        session.verification_stage = "Exit"
        session.verification_area = "Side Verification Area - Exit Gate"
        session.in_side_verification = True
        session.verification_reason = failure_reason
        session.exit_guard_name = guard_label
        if notes:
            session.notes = (session.notes or "") + f" [Exit Attempt Notes: {notes}]"
        _restore_slot_availability(db, session.slot_id, exit_time)
        _advance_queue_for_plate(db, "Exit", session.plate_number, "Diverted to Side Area", operator)
        _log_security_event(
            db,
            event_type="Exit Verification Required",
            details=f"Coupon {session.coupon_id or session.session_code} (Entry: {session.plate_number}, Exit: {session.exit_plate_number}): {failure_reason} Directed to Side Verification Area - Exit Gate.",
            severity="Warning"
        )
        _log_guard_activity(
            db, operator, "Side Area Routing", "Side Verification Area",
            session.plate_number, session.coupon_id, assigned_slot,
            f"Exit verification required ({failure_reason}). Routed to side verification area; exit lane kept clear."
        )

    db.commit()
    db.refresh(session)
    return session

@router.post("/verify-exit", response_model=SessionResponse)
def verify_exit_by_coupon(
    req: ExitVerifyRequest,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    c_id = req.coupon_id.strip().upper()
    session = db.query(ParkingSession).filter(ParkingSession.coupon_id == c_id).first()
    if not session:
        _log_security_event(
            db,
            event_type="Exit Verification Required",
            details=f"Unrecognized Coupon ID '{c_id}' presented with vehicle plate '{(req.plate_number or '').strip().upper() or 'UNREADABLE'}'. Directed to Side Verification Area so exit lane remains clear.",
            severity="Warning"
        )
        _log_guard_activity(
            db, admin, "Side Area Routing", "Side Verification Area",
            (req.plate_number or "").strip().upper() or "UNREADABLE", c_id, None,
            f"Unrecognized coupon '{c_id}' at exit; directed to side verification area to keep exit lane clear."
        )
        db.commit()
        raise HTTPException(
            status_code=404,
            detail=f"Coupon ID '{c_id}' not found in entry records. Direct vehicle to Side Verification Area so the exit lane remains clear."
        )

    if session.status == "Completed":
        raise HTTPException(status_code=400, detail=f"Coupon '{c_id}' has already completed checkout.")
    if session.status == "Verification Required":
        raise HTTPException(status_code=400, detail=f"Vehicle for coupon '{c_id}' is already in the Side Verification Area awaiting staff/admin verification.")
    if session.status == "Rejected":
        raise HTTPException(status_code=400, detail=f"Session for coupon '{c_id}' was rejected during verification.")

    updated = _process_exit_verification(
        db=db,
        session=session,
        operator=admin,
        coupon_id=c_id,
        exit_plate_number=req.plate_number,
        slot_number=req.slot_number,
        plate_unreadable=req.plate_unreadable,
        payment_method=req.payment_method,
        notes=req.notes
    )
    return _format_session_response(updated)

@router.post("/{session_id}/check-out", response_model=SessionResponse)
def check_out_vehicle(
    session_id: int,
    req: SessionCheckOut,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    session = db.query(ParkingSession).filter(ParkingSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Parking session not found")

    if session.status == "Completed":
        raise HTTPException(status_code=400, detail="Vehicle has already checked out.")
    if session.status == "Verification Required":
        raise HTTPException(status_code=400, detail="Vehicle is in the Side Verification Area awaiting staff/admin verification.")
    if session.status == "Rejected":
        raise HTTPException(status_code=400, detail="Session was rejected during verification.")

    # When coupon_id or exit_plate_number or plate_unreadable is supplied, run automated verification
    if req.coupon_id is not None or req.exit_plate_number is not None or req.plate_unreadable:
        updated = _process_exit_verification(
            db=db,
            session=session,
            operator=admin,
            coupon_id=req.coupon_id,
            exit_plate_number=req.exit_plate_number,
            slot_number=req.slot_number,
            plate_unreadable=req.plate_unreadable,
            payment_method=req.payment_method,
            notes=req.notes
        )
        return _format_session_response(updated)

    # Legacy direct checkout path (when no verification payload is provided)
    exit_time = utc_now()
    session.exit_plate_number = session.plate_number
    session.exit_guard_name = f"{admin.full_name} ({admin.role})"
    if not session.verification_status:
        is_valid_legacy, _ = _validate_plate_number(session.plate_number)
        session.verification_status = "Verified" if is_valid_legacy else "Verification Required"
    _finalize_checkout(db, session, req.payment_method, req.notes, exit_time)
    _log_guard_activity(
        db, admin, "Vehicle Exit", "Exit Lane",
        session.plate_number, session.coupon_id, session.slot.slot_number if session.slot else None,
        f"Direct checkout completed for '{session.plate_number}' (Fee: ₹{session.total_amount:.2f})."
    )

    db.commit()
    db.refresh(session)
    return _format_session_response(session)

@router.post("/{session_id}/verify", response_model=SessionResponse)
def verify_side_area_vehicle(
    session_id: int,
    req: SessionVerifyAction,
    admin: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    """Allow authorized parking staff/guard or admin to approve or reject a Verification Required vehicle."""
    session = db.query(ParkingSession).filter(ParkingSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Parking session not found")

    if session.status in ("Completed", "Rejected"):
        raise HTTPException(status_code=400, detail=f"Cannot verify a session that is already {session.status}.")

    if session.status != "Verification Required" and not session.in_side_verification:
        raise HTTPException(status_code=400, detail="This vehicle is not pending side verification.")

    action = req.action.strip().capitalize()
    if action not in ("Approve", "Reject"):
        raise HTTPException(status_code=400, detail="Action must be 'Approve' or 'Reject'.")

    now = utc_now()
    verifier = (req.verified_by or "").strip() or f"{admin.full_name} ({admin.role})"
    stage = session.verification_stage or "Entry"

    if action == "Approve":
        if stage == "Entry":
            candidate_plate = (req.corrected_plate_number or "").strip().upper() or session.plate_number
            is_valid, reason = _validate_plate_number(candidate_plate)
            if not is_valid:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot approve entry: {reason} Please enter a valid verified number plate."
                )

            active_dup = _find_active_session_by_plate(db, candidate_plate, exclude_id=session.id)
            if active_dup:
                raise HTTPException(
                    status_code=400,
                    detail=f"Vehicle {candidate_plate} already has an active session in slot {active_dup.slot.slot_number}."
                )

            target_slot_id = req.slot_id or session.slot_id
            slot = db.query(ParkingSlot).filter(ParkingSlot.id == target_slot_id).first()
            if not slot or not slot.is_active:
                raise HTTPException(status_code=404, detail="Selected parking slot is invalid or inactive.")
            if slot.status in ("Occupied", "Maintenance"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Slot {slot.slot_number} is currently {slot.status}. Please assign another available slot."
                )
            if slot.is_emergency_only and not session.is_emergency:
                raise HTTPException(
                    status_code=403,
                    detail=f"Slot {slot.slot_number} is reserved exclusively for authorized emergency vehicles."
                )

            reg_vehicle = _find_registered_vehicle_by_plate(db, candidate_plate)
            if reg_vehicle:
                session.vehicle_id = reg_vehicle.id
                session.user_id = session.user_id or reg_vehicle.user_id

            session.plate_number = candidate_plate
            session.slot_id = slot.id
            session.status = "Active"
            session.verification_status = "Approved"
            session.in_side_verification = False
            session.verification_area = None
            session.verified_by = verifier
            session.verified_at = now
            session.verification_notes = req.notes
            slot.status = "Occupied"

            if session.booking_id:
                b = db.query(AdvanceBooking).filter(AdvanceBooking.id == session.booking_id).first()
                if b:
                    b.status = "Completed"

            _log_security_event(
                db,
                event_type="Entry Verification Approved",
                details=f"Coupon {session.coupon_id} entry approved for plate '{candidate_plate}' in slot {slot.slot_number} by {verifier}.",
                severity="Info"
            )
            _log_guard_activity(
                db, admin, "Side Verification Approved", "Side Verification Area",
                candidate_plate, session.coupon_id, slot.slot_number,
                f"Approved entry for coupon {session.coupon_id} into slot {slot.slot_number}."
            )
        else:
            # Stage == Exit
            if req.corrected_plate_number and req.corrected_plate_number.strip():
                corrected = req.corrected_plate_number.strip().upper()
                is_valid, reason = _validate_plate_number(corrected)
                if not is_valid:
                    raise HTTPException(status_code=400, detail=f"Corrected exit plate invalid: {reason}")
                session.exit_plate_number = corrected

            session.verification_status = "Approved"
            session.in_side_verification = False
            session.verification_area = None
            session.verified_by = verifier
            session.verified_at = now
            session.verification_notes = req.notes
            session.exit_guard_name = verifier
            _finalize_checkout(db, session, req.payment_method, req.notes, now)

            slot_num = session.slot.slot_number if session.slot else None
            _log_security_event(
                db,
                event_type="Exit Verification Approved",
                details=f"Coupon {session.coupon_id} exit approved for plate '{session.plate_number}' by {verifier}.",
                severity="Info"
            )
            _log_guard_activity(
                db, admin, "Side Verification Approved", "Side Verification Area",
                session.plate_number, session.coupon_id, slot_num,
                f"Approved exit for coupon {session.coupon_id} (Fee: ₹{session.total_amount:.2f})."
            )
    else:
        # Action == Reject
        session.status = "Rejected"
        session.verification_status = "Rejected"
        session.in_side_verification = False
        session.verification_area = None
        session.verified_by = verifier
        session.verified_at = now
        session.verification_notes = req.notes

        if stage == "Exit":
            _restore_slot_availability(db, session.slot_id, now)

        slot_num = session.slot.slot_number if session.slot else None
        _log_security_event(
            db,
            event_type=f"{stage} Verification Rejected",
            details=f"Coupon {session.coupon_id} ({session.plate_number}) {stage.lower()} rejected by {verifier}. Notes: {req.notes or 'None'}",
            severity="High"
        )
        _log_guard_activity(
            db, admin, "Side Verification Rejected", "Side Verification Area",
            session.plate_number, session.coupon_id, slot_num,
            f"Rejected {stage.lower()} for coupon {session.coupon_id}. Notes: {req.notes or 'None'}"
        )

    db.commit()
    db.refresh(session)
    return _format_session_response(session)
