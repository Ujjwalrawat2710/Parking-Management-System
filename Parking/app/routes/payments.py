import datetime
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import Payment, ParkingSession, AdvanceBooking, User, utc_now
from app.schemas import PaymentCreate, PaymentResponse
from app.auth import require_user, require_admin

router = APIRouter(prefix="/api/payments", tags=["Payments"])

def _format_payment_response(p: Payment) -> PaymentResponse:
    return PaymentResponse(
        id=p.id,
        transaction_id=p.transaction_id,
        user_id=p.user_id,
        session_id=p.session_id,
        booking_id=p.booking_id,
        amount=p.amount,
        payment_method=p.payment_method,
        payment_status=p.payment_status,
        payment_type=p.payment_type,
        paid_at=p.paid_at,
        notes=p.notes,
        user_name=p.user.full_name if p.user else "Walk-in Guest"
    )

@router.get("/my", response_model=List[PaymentResponse])
def get_my_payments(
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    payments = db.query(Payment).filter(
        Payment.user_id == current_user.id
    ).order_by(Payment.paid_at.desc()).all()
    return [_format_payment_response(p) for p in payments]

@router.get("/all", response_model=List[PaymentResponse])
def get_all_payments(
    payment_type: Optional[str] = None,
    payment_method: Optional[str] = None,
    search: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(Payment)
    if payment_type:
        query = query.filter(Payment.payment_type == payment_type)
    if payment_method:
        query = query.filter(Payment.payment_method == payment_method)
    if search:
        search_fmt = f"%{search}%"
        query = query.filter(
            or_(
                Payment.transaction_id.ilike(search_fmt),
                Payment.notes.ilike(search_fmt)
            )
        )
    payments = query.order_by(Payment.paid_at.desc()).all()
    return [_format_payment_response(p) for p in payments]

@router.post("", response_model=PaymentResponse)
def create_payment(
    req: PaymentCreate,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    if req.amount <= 0:
        raise HTTPException(status_code=400, detail="Payment amount must be greater than zero.")

    tx_id = f"TXN-{utc_now().strftime('%y%m%d%H%M')}-{secrets.token_hex(3).upper()}"
    payment = Payment(
        transaction_id=tx_id,
        user_id=current_user.id,
        session_id=req.session_id,
        booking_id=req.booking_id,
        amount=req.amount,
        payment_method=req.payment_method,
        payment_status="Paid",
        payment_type=req.payment_type,
        paid_at=utc_now(),
        notes=req.notes or f"Online payment processed successfully via {req.payment_method}"
    )
    db.add(payment)

    # If linked to session, update its payment status
    if req.session_id:
        sess = db.query(ParkingSession).filter(ParkingSession.id == req.session_id).first()
        if sess:
            sess.payment_status = "Paid"

    db.commit()
    db.refresh(payment)
    return _format_payment_response(payment)
