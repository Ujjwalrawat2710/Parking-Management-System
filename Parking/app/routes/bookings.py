import datetime
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from app.database import get_db
from app.models import AdvanceBooking, ParkingSlot, Vehicle, User, SystemSetting, utc_now
from app.schemas import BookingCreate, BookingStatusUpdate, BookingResponse
from app.auth import require_user, require_admin
from app.plate_validator import validate_indian_plate

router = APIRouter(prefix="/api/bookings", tags=["Advance Bookings"])

ALLOWED_EMERGENCY_SERVICES = {"Police", "Ambulance", "Fire Brigade", "Authorized Emergency"}

def _format_booking_response(b: AdvanceBooking) -> BookingResponse:
    return BookingResponse(
        id=b.id,
        booking_code=b.booking_code,
        user_id=b.user_id,
        slot_id=b.slot_id,
        vehicle_id=b.vehicle_id,
        plate_number=b.plate_number,
        start_time=b.start_time,
        end_time=b.end_time,
        estimated_amount=b.estimated_amount,
        status=b.status,
        is_emergency=bool(b.is_emergency),
        emergency_service_type=b.emergency_service_type,
        priority_level=b.priority_level or "Normal",
        authorization_code=b.authorization_code,
        notes=b.notes,
        created_at=b.created_at,
        slot_number=b.slot.slot_number if b.slot else "Unknown",
        slot_floor=b.slot.floor if b.slot else "Unknown",
        user_full_name=b.user.full_name if b.user else "Unknown"
    )

@router.get("/my", response_model=List[BookingResponse])
def get_my_bookings(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    bookings = db.query(AdvanceBooking).filter(
        AdvanceBooking.user_id == current_user.id
    ).order_by(AdvanceBooking.start_time.desc()).all()
    return [_format_booking_response(b) for b in bookings]

@router.post("", response_model=BookingResponse)
def create_booking(
    req: BookingCreate,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    now = utc_now()
    start = req.start_time
    end = req.end_time

    # Normalize to offset-naive UTC datetime to prevent comparison TypeErrors with SQLite naive timestamps
    if start.tzinfo is not None:
        start = start.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    if end.tzinfo is not None:
        end = end.astimezone(datetime.timezone.utc).replace(tzinfo=None)

    if end <= start:
        raise HTTPException(status_code=400, detail="Reservation end time must be after start time.")

    if (end - start).total_seconds() < 900:
        raise HTTPException(status_code=400, detail="Reservation duration must be at least 15 minutes.")

    if start < now - datetime.timedelta(minutes=10):
        raise HTTPException(status_code=400, detail="Reservation start time cannot be in the past. Please choose an upcoming time.")

    # Check slot
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == req.slot_id).first()
    if not slot or not slot.is_active:
        raise HTTPException(status_code=404, detail="Selected parking slot is invalid or inactive.")

    if slot.status == "Maintenance":
        raise HTTPException(status_code=400, detail=f"Slot {slot.slot_number} is currently under maintenance and cannot be reserved.")

    if slot.status == "Occupied" and start <= now + datetime.timedelta(minutes=30):
        raise HTTPException(status_code=400, detail=f"Slot {slot.slot_number} is currently occupied and unavailable for immediate booking.")

    # Emergency slot protection & authorization check
    is_emergency = bool(req.is_emergency)
    emergency_service = (req.emergency_service_type or "").strip() if req.emergency_service_type else None
    auth_code = (req.authorization_code or "").strip() if req.authorization_code else None

    if slot.is_emergency_only and not is_emergency:
        raise HTTPException(
            status_code=403,
            detail=f"Slot {slot.slot_number} is reserved exclusively for authorized emergency vehicles ({slot.emergency_service_type or 'Police / Ambulance / Fire Brigade'}). Ordinary vehicles cannot book this slot."
        )

    if is_emergency:
        if not emergency_service or emergency_service not in ALLOWED_EMERGENCY_SERVICES:
            raise HTTPException(
                status_code=400,
                detail="Authorized emergency booking requires a valid service type: Police, Ambulance, Fire Brigade, or Authorized Emergency."
            )
        if not auth_code:
            raise HTTPException(
                status_code=400,
                detail="Authorized emergency booking requires an official authorization / badge code."
            )

    # Check for overlapping bookings
    overlap = db.query(AdvanceBooking).filter(
        AdvanceBooking.slot_id == req.slot_id,
        AdvanceBooking.status.in_(["Pending", "Confirmed"]),
        AdvanceBooking.start_time < end,
        AdvanceBooking.end_time > start
    ).first()

    if overlap:
        o_start = overlap.start_time.strftime('%d/%m/%Y %I:%M %p')
        o_end = overlap.end_time.strftime('%d/%m/%Y %I:%M %p')
        raise HTTPException(
            status_code=400,
            detail=f"Slot {slot.slot_number} is already reserved from {o_start} to {o_end}. Please choose another time slot or select a different parking slot."
        )

    # Validate vehicle ownership if vehicle_id provided
    vehicle_id = req.vehicle_id
    if vehicle_id:
        v = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
        if v and v.user_id != current_user.id and current_user.role != "ADMIN":
            raise HTTPException(status_code=403, detail="The selected vehicle does not belong to your account.")

    plate = req.plate_number.strip().upper()
    is_valid_plate, plate_reason = validate_indian_plate(plate)
    if not is_valid_plate:
        raise HTTPException(status_code=400, detail=plate_reason)

    # Calculate duration and fee
    duration_hours = max(0.5, (end - start).total_seconds() / 3600.0)
    rate = 0.0 if (slot.is_emergency_only or is_emergency) else (slot.hourly_rate if slot.hourly_rate is not None else 20.0)
    estimated_amount = round(duration_hours * rate, 2)
    priority_level = "Critical Emergency" if is_emergency else "Normal"

    code_suffix = secrets.token_hex(3).upper()
    booking_code = f"{'EM-' if is_emergency else ''}BK-{start.strftime('%Y%m%d')}-{code_suffix}"

    booking = AdvanceBooking(
        booking_code=booking_code,
        user_id=current_user.id,
        slot_id=slot.id,
        vehicle_id=vehicle_id,
        plate_number=plate,
        start_time=start,
        end_time=end,
        estimated_amount=estimated_amount,
        status="Confirmed",
        is_emergency=is_emergency,
        emergency_service_type=emergency_service,
        priority_level=priority_level,
        authorization_code=auth_code,
        notes=req.notes,
        created_at=utc_now()
    )
    db.add(booking)

    # If the booking starts within the next 2 hours (or is emergency), set slot to Reserved
    if (start <= now + datetime.timedelta(hours=2) or is_emergency) and slot.status == "Available":
        slot.status = "Reserved"

    db.commit()
    db.refresh(booking)
    return _format_booking_response(booking)

@router.post("/{booking_id}/cancel", response_model=BookingResponse)
def cancel_booking(
    booking_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    booking = db.query(AdvanceBooking).filter(AdvanceBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    if booking.user_id != current_user.id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")

    if booking.status in ["Cancelled", "Completed"]:
        raise HTTPException(status_code=400, detail=f"Booking is already {booking.status.lower()}")

    booking.status = "Cancelled"

    # If slot was reserved, check if any other active booking exists; if not, return slot to Available
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == booking.slot_id).first()
    if slot and slot.status == "Reserved":
        active_remaining = db.query(AdvanceBooking).filter(
            AdvanceBooking.slot_id == slot.id,
            AdvanceBooking.id != booking.id,
            AdvanceBooking.status.in_(["Pending", "Confirmed"]),
            AdvanceBooking.end_time > utc_now()
        ).count()
        if active_remaining == 0:
            slot.status = "Available"

    db.commit()
    db.refresh(booking)
    return _format_booking_response(booking)

@router.get("/all", response_model=List[BookingResponse])
def get_all_bookings(
    status: Optional[str] = None,
    search: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(AdvanceBooking)
    if status:
        query = query.filter(AdvanceBooking.status == status)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            or_(
                AdvanceBooking.booking_code.ilike(search_fmt),
                AdvanceBooking.plate_number.ilike(search_fmt)
            )
        )

    bookings = query.order_by(AdvanceBooking.is_emergency.desc(), AdvanceBooking.created_at.desc()).all()
    return [_format_booking_response(b) for b in bookings]

@router.put("/{booking_id}/status", response_model=BookingResponse)
def update_booking_status(
    booking_id: int,
    req: BookingStatusUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    booking = db.query(AdvanceBooking).filter(AdvanceBooking.id == booking_id).first()
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    booking.status = req.status
    if req.status == "Cancelled":
        slot = db.query(ParkingSlot).filter(ParkingSlot.id == booking.slot_id).first()
        if slot and slot.status == "Reserved":
            slot.status = "Available"

    db.commit()
    db.refresh(booking)
    return _format_booking_response(booking)
