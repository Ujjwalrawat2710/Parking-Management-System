from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Vehicle, User
from app.schemas import VehicleCreate, VehicleResponse
from app.auth import require_user, require_admin
from app.plate_validator import validate_indian_plate, normalize_plate

router = APIRouter(prefix="/api/vehicles", tags=["Vehicles"])

@router.get("/my", response_model=List[VehicleResponse])
def get_my_vehicles(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    return db.query(Vehicle).filter(Vehicle.user_id == current_user.id).order_by(Vehicle.id.desc()).all()

@router.post("", response_model=VehicleResponse)
def register_vehicle(
    req: VehicleCreate,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    plate = req.plate_number.strip().upper()
    is_valid, reason = validate_indian_plate(plate)
    if not is_valid:
        raise HTTPException(status_code=400, detail=reason)

    norm_plate = normalize_plate(plate)
    existing_vehicles = db.query(Vehicle).filter(Vehicle.user_id == current_user.id).all()
    if any(normalize_plate(v.plate_number) == norm_plate for v in existing_vehicles):
        raise HTTPException(status_code=400, detail="This vehicle plate is already registered in your account.")

    vehicle = Vehicle(
        user_id=current_user.id,
        plate_number=plate,
        vehicle_type=req.vehicle_type,
        make_model=req.make_model,
        color=req.color
    )
    db.add(vehicle)
    db.commit()
    db.refresh(vehicle)
    return vehicle

@router.delete("/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found")

    if vehicle.user_id != current_user.id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to delete this vehicle")

    db.delete(vehicle)
    db.commit()
    return {"message": "Vehicle removed successfully"}

@router.get("/all", response_model=List[VehicleResponse])
def get_all_vehicles(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return db.query(Vehicle).order_by(Vehicle.id.desc()).all()

