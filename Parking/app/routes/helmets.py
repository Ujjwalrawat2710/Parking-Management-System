import datetime
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import HelmetInventory, HelmetRental, User, Payment, utc_now
from app.schemas import (
    HelmetCreate, HelmetUpdate, HelmetResponse,
    HelmetRentalRequest, HelmetRentalResponse
)
from app.auth import require_user, require_admin

router = APIRouter(prefix="/api/helmets", tags=["Helmet Rentals"])

def _format_rental(r: HelmetRental) -> HelmetRentalResponse:
    return HelmetRentalResponse(
        id=r.id,
        rental_code=r.rental_code,
        helmet_id=r.helmet_id,
        helmet_code=r.helmet.helmet_code if r.helmet else "Unknown",
        helmet_size=r.helmet.size if r.helmet else "M",
        user_id=r.user_id,
        user_name=r.user.full_name if r.user else "Unknown",
        request_time=r.request_time,
        rental_start=r.rental_start,
        rental_end=r.rental_end,
        fee=r.fee,
        status=r.status,
        payment_status=r.payment_status,
        notes=r.notes
    )

@router.get("", response_model=List[HelmetResponse])
def list_helmets(
    size: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(HelmetInventory)
    if size:
        query = query.filter(HelmetInventory.size == size)
    if status:
        query = query.filter(HelmetInventory.status == status)
    return query.order_by(HelmetInventory.helmet_code).all()

@router.post("", response_model=HelmetResponse)
def add_helmet(
    req: HelmetCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    code = req.helmet_code.strip().upper()
    if db.query(HelmetInventory).filter(HelmetInventory.helmet_code == code).first():
        raise HTTPException(status_code=400, detail="Helmet code already exists")

    helmet = HelmetInventory(
        helmet_code=code,
        size=req.size,
        condition=req.condition,
        status=req.status,
        rental_price=req.rental_price
    )
    db.add(helmet)
    db.commit()
    db.refresh(helmet)
    return helmet

@router.put("/{helmet_id}", response_model=HelmetResponse)
def update_helmet(
    helmet_id: int,
    req: HelmetUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    h = db.query(HelmetInventory).filter(HelmetInventory.id == helmet_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Helmet not found")

    if req.size is not None:
        h.size = req.size
    if req.condition is not None:
        h.condition = req.condition
    if req.status is not None:
        h.status = req.status
    if req.rental_price is not None:
        h.rental_price = req.rental_price

    db.commit()
    db.refresh(h)
    return h

@router.delete("/{helmet_id}")
def delete_helmet(
    helmet_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    h = db.query(HelmetInventory).filter(HelmetInventory.id == helmet_id).first()
    if not h:
        raise HTTPException(status_code=404, detail="Helmet not found")
    if h.status == "Rented":
        raise HTTPException(status_code=400, detail="Cannot delete a helmet that is currently rented out.")

    db.delete(h)
    db.commit()
    return {"message": "Helmet deleted successfully"}

@router.post("/rent", response_model=HelmetRentalResponse)
def request_helmet_rental(
    req: HelmetRentalRequest,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    helmet = db.query(HelmetInventory).filter(HelmetInventory.id == req.helmet_id).first()
    if not helmet:
        raise HTTPException(status_code=404, detail="Helmet not found")

    if helmet.status != "Available":
        raise HTTPException(status_code=400, detail=f"This helmet is currently {helmet.status.lower()}.")

    # Check if user already has an active or requested helmet rental
    active = db.query(HelmetRental).filter(
        HelmetRental.user_id == current_user.id,
        HelmetRental.status.in_(["Requested", "Active"])
    ).first()
    if active:
        raise HTTPException(status_code=400, detail="You already have an active helmet rental.")

    now = utc_now()
    rental_code = f"HLM-R-{now.strftime('%y%m%d%H%M')}-{secrets.token_hex(2).upper()}"

    rental = HelmetRental(
        rental_code=rental_code,
        helmet_id=helmet.id,
        user_id=current_user.id,
        request_time=now,
        rental_start=now,
        fee=helmet.rental_price,
        status="Active",
        payment_status="Unpaid",
        notes=req.notes
    )
    db.add(rental)
    helmet.status = "Rented"
    db.commit()
    db.refresh(rental)
    return _format_rental(rental)

@router.post("/rentals/{rental_id}/return", response_model=HelmetRentalResponse)
def return_helmet(
    rental_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    rental = db.query(HelmetRental).filter(HelmetRental.id == rental_id).first()
    if not rental:
        raise HTTPException(status_code=404, detail="Rental record not found")

    if rental.user_id != current_user.id and current_user.role != "ADMIN":
        raise HTTPException(status_code=403, detail="Not authorized to process this return")

    if rental.status == "Returned":
        raise HTTPException(status_code=400, detail="Helmet is already marked as returned")

    now = utc_now()
    rental.rental_end = now
    rental.status = "Returned"
    rental.payment_status = "Paid"

    helmet = db.query(HelmetInventory).filter(HelmetInventory.id == rental.helmet_id).first()
    if helmet:
        helmet.status = "Available"

    # Record Payment transaction
    tx_id = f"TXN-HLM-{rental.id}-{secrets.token_hex(3).upper()}"
    p = Payment(
        transaction_id=tx_id,
        user_id=rental.user_id,
        amount=rental.fee,
        payment_method="Cash / Card",
        payment_status="Paid",
        payment_type="Helmet Rental",
        paid_at=now,
        notes=f"Helmet rental return fee for helmet {helmet.helmet_code if helmet else ''}"
    )
    db.add(p)

    db.commit()
    db.refresh(rental)
    return _format_rental(rental)

@router.get("/rentals/my", response_model=List[HelmetRentalResponse])
def get_my_rentals(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    rentals = db.query(HelmetRental).filter(
        HelmetRental.user_id == current_user.id
    ).order_by(HelmetRental.request_time.desc()).all()
    return [_format_rental(r) for r in rentals]

@router.get("/rentals/all", response_model=List[HelmetRentalResponse])
def get_all_rentals(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    rentals = db.query(HelmetRental).order_by(HelmetRental.request_time.desc()).all()
    return [_format_rental(r) for r in rentals]
