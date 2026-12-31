from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import ParkingSlot, User
from app.schemas import SlotCreate, SlotUpdate, SlotResponse
from app.auth import require_admin, require_user

router = APIRouter(prefix="/api/slots", tags=["Parking Slots"])

@router.get("", response_model=List[SlotResponse])
def list_slots(
    floor: Optional[str] = None,
    slot_type: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    query = db.query(ParkingSlot)
    if is_active is not None:
        query = query.filter(ParkingSlot.is_active == is_active)
    if floor:
        query = query.filter(ParkingSlot.floor == floor)
    if slot_type:
        query = query.filter(ParkingSlot.slot_type == slot_type)
    if status:
        query = query.filter(ParkingSlot.status == status)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            or_(
                ParkingSlot.slot_number.ilike(search_fmt),
                ParkingSlot.floor.ilike(search_fmt),
                ParkingSlot.slot_type.ilike(search_fmt)
            )
        )
    return query.order_by(ParkingSlot.floor, ParkingSlot.slot_number).all()

@router.get("/{slot_id}", response_model=SlotResponse)
def get_slot(slot_id: int, db: Session = Depends(get_db)):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")
    return slot

@router.post("", response_model=SlotResponse)
def create_slot(
    req: SlotCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    existing = db.query(ParkingSlot).filter(ParkingSlot.slot_number == req.slot_number.strip().upper()).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Slot number '{req.slot_number}' already exists.")

    slot = ParkingSlot(
        slot_number=req.slot_number.strip().upper(),
        floor=req.floor.strip(),
        slot_type=req.slot_type,
        status=req.status,
        hourly_rate=req.hourly_rate,
        is_active=req.is_active
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot

@router.put("/{slot_id}", response_model=SlotResponse)
def update_slot(
    slot_id: int,
    req: SlotUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")

    if req.floor is not None:
        slot.floor = req.floor.strip()
    if req.slot_type is not None:
        slot.slot_type = req.slot_type
    if req.status is not None:
        slot.status = req.status
    if req.hourly_rate is not None:
        slot.hourly_rate = req.hourly_rate
    if req.is_active is not None:
        slot.is_active = req.is_active

    db.commit()
    db.refresh(slot)
    return slot

@router.delete("/{slot_id}")
def delete_slot(
    slot_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    slot = db.query(ParkingSlot).filter(ParkingSlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Parking slot not found")

    # Check if slot has active sessions or upcoming bookings
    if slot.status == "Occupied":
        raise HTTPException(status_code=400, detail="Cannot delete a slot that is currently occupied.")

    db.delete(slot)
    db.commit()
    return {"message": "Parking slot removed successfully"}

