import datetime
import math
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import EVStation, EVSession, User, Payment, utc_now
from app.schemas import (
    EVStationCreate, EVStationUpdate, EVStationResponse,
    EVReserveRequest, EVSessionResponse
)
from app.auth import require_user, require_admin

router = APIRouter(prefix="/api/ev", tags=["EV Charging"])

def _format_ev_session(s: EVSession) -> EVSessionResponse:
    return EVSessionResponse(
        id=s.id,
        session_code=s.session_code,
        station_id=s.station_id,
        station_name=s.station.name if s.station else "Unknown",
        user_id=s.user_id,
        user_name=s.user.full_name if s.user else "Unknown",
        plate_number=s.plate_number,
        start_time=s.start_time,
        end_time=s.end_time,
        duration_minutes=s.duration_minutes,
        energy_consumed_kwh=s.energy_consumed_kwh,
        total_amount=s.total_amount,
        status=s.status,
        payment_status=s.payment_status
    )

@router.get("/stations", response_model=List[EVStationResponse])
def list_stations(
    floor: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(EVStation).filter(EVStation.is_active == True)
    if floor:
        query = query.filter(EVStation.floor == floor)
    if status:
        query = query.filter(EVStation.status == status)
    return query.order_by(EVStation.station_code).all()

@router.post("/stations", response_model=EVStationResponse)
def create_station(
    req: EVStationCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    code = req.station_code.strip().upper()
    if db.query(EVStation).filter(EVStation.station_code == code).first():
        raise HTTPException(status_code=400, detail="Station code already exists.")

    station = EVStation(
        station_code=code,
        name=req.name,
        connector_type=req.connector_type,
        power_output_kw=req.power_output_kw,
        floor=req.floor,
        status=req.status,
        hourly_rate=req.hourly_rate,
        is_active=True
    )
    db.add(station)
    db.commit()
    db.refresh(station)
    return station

@router.put("/stations/{station_id}", response_model=EVStationResponse)
def update_station(
    station_id: int,
    req: EVStationUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    station = db.query(EVStation).filter(EVStation.id == station_id).first()
    if not station:
        raise HTTPException(status_code=404, detail="Station not found")

    if req.name is not None:
        station.name = req.name
    if req.connector_type is not None:
        station.connector_type = req.connector_type
    if req.power_output_kw is not None:
        station.power_output_kw = req.power_output_kw
    if req.floor is not None:
        station.floor = req.floor
    if req.status is not None:
        station.status = req.status
    if req.hourly_rate is not None:
        station.hourly_rate = req.hourly_rate
    if req.is_active is not None:
        station.is_active = req.is_active

    db.commit()
    db.refresh(station)
    return station

@router.delete("/stations/{station_id}")
def delete_station(
    station_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    station = db.query(EVStation).filter(EVStation.id == station_id).first()
    if not station:
        raise HTTPException(status_code=404, detail="Station not found")
    if station.status == "Occupied":
        raise HTTPException(status_code=400, detail="Cannot delete station with an active charging session.")

    db.delete(station)
    db.commit()
    return {"message": "EV charging station deleted successfully."}

@router.post("/reserve", response_model=EVSessionResponse)
def reserve_station(
    req: EVReserveRequest,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    station = db.query(EVStation).filter(EVStation.id == req.station_id).first()
    if not station or not station.is_active:
        raise HTTPException(status_code=404, detail="EV station not found or inactive")

    if station.status != "Available":
        raise HTTPException(status_code=400, detail=f"EV station is currently {station.status.lower()}")

    # Check if user already has an active charging session
    existing_active = db.query(EVSession).filter(
        EVSession.user_id == current_user.id,
        EVSession.status.in_(["Reserved", "Charging"])
    ).first()
    if existing_active:
        raise HTTPException(status_code=400, detail="You already have an active EV charging session.")

    now = utc_now()
    session_code = f"EV-{now.strftime('%y%m%d%H%M')}-{secrets.token_hex(2).upper()}"

    session = EVSession(
        session_code=session_code,
        station_id=station.id,
        user_id=current_user.id,
        vehicle_id=req.vehicle_id,
        plate_number=req.plate_number.strip().upper(),
        start_time=now,
        status="Charging",
        payment_status="Unpaid"
    )
    db.add(session)
    station.status = "Occupied"
    db.commit()
    db.refresh(session)
    return _format_ev_session(session)

@router.post("/sessions/{session_id}/complete", response_model=EVSessionResponse)
def complete_charging(
    session_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    session = db.query(EVSession).filter(EVSession.id == session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="EV session not found")

    if session.user_id != current_user.id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to complete this session")

    if session.status == "Completed":
        raise HTTPException(status_code=400, detail="Session is already completed")

    now = utc_now()
    total_seconds = (now - session.start_time).total_seconds()
    duration_mins = max(1, int(total_seconds / 60))
    duration_hours = max(0.1, duration_mins / 60.0)

    # Estimate kWh delivered based on station power output and duration
    station = db.query(EVStation).filter(EVStation.id == session.station_id).first()
    rate = station.hourly_rate if station else 25.0
    power = station.power_output_kw if station else 22.0

    energy_kwh = round(power * duration_hours * 0.9, 2)  # 90% real-world efficiency
    total_amount = round(duration_hours * rate, 2)

    session.end_time = now
    session.duration_minutes = duration_mins
    session.energy_consumed_kwh = energy_kwh
    session.total_amount = total_amount
    session.status = "Completed"
    session.payment_status = "Paid"

    if station:
        station.status = "Available"

    # Record Payment entry
    tx_id = f"TXN-EV-{session.id}-{secrets.token_hex(3).upper()}"
    p = Payment(
        transaction_id=tx_id,
        user_id=session.user_id,
        amount=total_amount,
        payment_method="Card / Online",
        payment_status="Paid",
        payment_type="EV Charging",
        paid_at=now,
        notes=f"EV Charging Fee: {energy_kwh} kWh ({duration_mins} mins) at {station.name if station else 'Station'}"
    )
    db.add(p)

    db.commit()
    db.refresh(session)
    return _format_ev_session(session)

@router.get("/sessions/my", response_model=List[EVSessionResponse])
def get_my_ev_sessions(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    sessions = db.query(EVSession).filter(
        EVSession.user_id == current_user.id
    ).order_by(EVSession.start_time.desc()).all()
    return [_format_ev_session(s) for s in sessions]

@router.get("/sessions/all", response_model=List[EVSessionResponse])
def get_all_ev_sessions(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    sessions = db.query(EVSession).order_by(EVSession.start_time.desc()).all()
    return [_format_ev_session(s) for s in sessions]
