import datetime
from typing import Dict, Any, List
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import (
    ParkingSlot, ParkingSession, Payment, EVSession,
    HelmetRental, EmergencyReport, StaffMember, AdvanceBooking, User, utc_now
)
from app.schemas import DashboardStats
from app.auth import require_admin

router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])

@router.get("/dashboard-stats", response_model=DashboardStats)
def get_dashboard_stats(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    total_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True).count()
    available_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Available").count()
    occupied_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Occupied").count()
    reserved_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Reserved").count()
    maintenance_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Maintenance").count()

    active_vehicles_count = db.query(ParkingSession).filter(ParkingSession.status == "Active").count()

    today_start = utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_revenue_res = db.query(func.sum(Payment.amount)).filter(
        Payment.payment_status == "Paid",
        Payment.paid_at >= today_start
    ).scalar()
    today_revenue = float(today_revenue_res) if today_revenue_res else 0.0

    total_revenue_res = db.query(func.sum(Payment.amount)).filter(
        Payment.payment_status == "Paid"
    ).scalar()
    total_revenue = float(total_revenue_res) if total_revenue_res else 0.0

    active_ev_sessions = db.query(EVSession).filter(EVSession.status.in_(["Reserved", "Charging"])).count()
    active_helmet_rentals = db.query(HelmetRental).filter(HelmetRental.status == "Active").count()
    open_emergencies = db.query(EmergencyReport).filter(EmergencyReport.status.in_(["Reported", "Investigating", "Dispatched"])).count()
    guards_on_duty = db.query(StaffMember).filter(StaffMember.status == "On Duty").count()

    return DashboardStats(
        total_slots=total_slots,
        available_slots=available_slots,
        occupied_slots=occupied_slots,
        reserved_slots=reserved_slots,
        maintenance_slots=maintenance_slots,
        active_vehicles_count=active_vehicles_count,
        today_revenue=round(today_revenue, 2),
        total_revenue=round(total_revenue, 2),
        active_ev_sessions=active_ev_sessions,
        active_helmet_rentals=active_helmet_rentals,
        open_emergencies=open_emergencies,
        guards_on_duty=guards_on_duty
    )

@router.get("/summary")
def get_reports_summary(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    # Occupancy by floor
    floors = db.query(ParkingSlot.floor).distinct().all()
    floor_stats = []
    for (flr,) in floors:
        total = db.query(ParkingSlot).filter(ParkingSlot.floor == flr, ParkingSlot.is_active == True).count()
        occupied = db.query(ParkingSlot).filter(ParkingSlot.floor == flr, ParkingSlot.is_active == True, ParkingSlot.status == "Occupied").count()
        available = db.query(ParkingSlot).filter(ParkingSlot.floor == flr, ParkingSlot.is_active == True, ParkingSlot.status == "Available").count()
        floor_stats.append({
            "floor": flr,
            "total": total,
            "occupied": occupied,
            "available": available,
            "occupancy_rate": round((occupied / total * 100), 1) if total > 0 else 0
        })

    # Revenue by payment_type
    rev_types = db.query(Payment.payment_type, func.sum(Payment.amount), func.count(Payment.id)).filter(
        Payment.payment_status == "Paid"
    ).group_by(Payment.payment_type).all()
    revenue_breakdown = [
        {"type": t, "amount": round(float(amt), 2), "count": count}
        for t, amt, count in rev_types
    ]

    # Payment methods breakdown
    pm_types = db.query(Payment.payment_method, func.sum(Payment.amount), func.count(Payment.id)).filter(
        Payment.payment_status == "Paid"
    ).group_by(Payment.payment_method).all()
    method_breakdown = [
        {"method": m, "amount": round(float(amt), 2), "count": count}
        for m, amt, count in pm_types
    ]

    return {
        "floor_occupancy": floor_stats,
        "revenue_breakdown": revenue_breakdown,
        "payment_methods": method_breakdown
    }
