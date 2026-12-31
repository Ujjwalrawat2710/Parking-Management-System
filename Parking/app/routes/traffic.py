from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    ParkingSlot, ParkingSession, TrafficQueueItem, GuardActivityLog,
    SecurityLog, SystemSetting, User, utc_now
)
from app.schemas import (
    TrafficQueueCreate, TrafficQueueActionRequest, TrafficLaneFlowRequest,
    TrafficQueueResponse, GuardActivityResponse, TrafficStatusResponse
)
from app.auth import require_guard_or_admin

router = APIRouter(prefix="/api/traffic", tags=["Guard Traffic Management"])


def _get_flow_mode(db: Session) -> str:
    setting = db.query(SystemSetting).filter(SystemSetting.key == "traffic_flow_mode").first()
    return setting.value if setting else "Normal"


def _compute_traffic_metrics(db: Session):
    entry_waiting = db.query(TrafficQueueItem).filter(
        TrafficQueueItem.lane == "Entry",
        TrafficQueueItem.status == "Waiting"
    ).order_by(TrafficQueueItem.created_at.asc()).all()

    exit_waiting = db.query(TrafficQueueItem).filter(
        TrafficQueueItem.lane == "Exit",
        TrafficQueueItem.status == "Waiting"
    ).order_by(TrafficQueueItem.created_at.asc()).all()

    side_count = db.query(ParkingSession).filter(ParkingSession.in_side_verification == True).count()

    total_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True).count()
    available_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Available").count()
    occupied_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Occupied").count()
    reserved_slots = db.query(ParkingSlot).filter(ParkingSlot.is_active == True, ParkingSlot.status == "Reserved").count()
    occupancy_percent = round((occupied_slots / total_slots) * 100.0, 1) if total_slots > 0 else 0.0

    flow_mode = _get_flow_mode(db)
    entry_cnt = len(entry_waiting)
    exit_cnt = len(exit_waiting)

    alerts = []
    if entry_cnt >= 3:
        alerts.append(f"CONGESTION ALERT: Entry queue has {entry_cnt} waiting vehicles. Enable Heavy Traffic Express or divert delayed vehicles to Side Area.")
    elif entry_cnt == 2:
        alerts.append("MODERATE TRAFFIC: Entry lane has 2 vehicles waiting. Expedite slot assignment.")

    if exit_cnt >= 3:
        alerts.append(f"CONGESTION ALERT: Exit queue has {exit_cnt} waiting vehicles. Route verification issues to Side Area to keep Exit lane clear.")
    elif exit_cnt == 2:
        alerts.append("MODERATE TRAFFIC: Exit lane has 2 vehicles waiting. Expedite coupon checks.")

    if occupancy_percent >= 85.0:
        alerts.append(f"CAPACITY ALERT: Facility is {occupancy_percent}% full ({available_slots} slots available).")
    if side_count >= 2:
        alerts.append(f"SIDE AREA NOTICE: {side_count} vehicles awaiting side verification. Main entry/exit lanes remain unblocked.")

    if entry_cnt >= 3 or exit_cnt >= 3 or occupancy_percent >= 90.0:
        congestion_level = "Heavy Congestion"
    elif entry_cnt >= 2 or exit_cnt >= 2 or occupancy_percent >= 75.0 or flow_mode == "Heavy Traffic Express":
        congestion_level = "Moderate"
    else:
        congestion_level = "Normal"

    entry_lane_status = "Express Flow (Unblocked)" if flow_mode == "Heavy Traffic Express" else (
        "Heavy Queue - Diverting" if entry_cnt >= 3 else "Open & Clear"
    )
    exit_lane_status = "Express Flow (Unblocked)" if flow_mode == "Heavy Traffic Express" else (
        "Heavy Queue - Diverting" if exit_cnt >= 3 else "Open & Clear"
    )

    return {
        "flow_mode": flow_mode,
        "congestion_level": congestion_level,
        "alerts": alerts,
        "entry_lane_status": entry_lane_status,
        "exit_lane_status": exit_lane_status,
        "entry_queue_count": entry_cnt,
        "exit_queue_count": exit_cnt,
        "side_verification_count": side_count,
        "total_slots": total_slots,
        "available_slots": available_slots,
        "occupied_slots": occupied_slots,
        "reserved_slots": reserved_slots,
        "occupancy_percent": occupancy_percent,
        "entry_queue": entry_waiting,
        "exit_queue": exit_waiting,
    }


def _record_guard_log(
    db: Session,
    user: User,
    action_type: str,
    lane: str,
    details: str,
    traffic_status: str,
    plate_number: Optional[str] = None,
    coupon_id: Optional[str] = None,
    slot_number: Optional[str] = None,
):
    db.add(GuardActivityLog(
        guard_user_id=user.id,
        guard_name=f"{user.full_name} ({user.role})",
        action_type=action_type,
        lane=lane,
        plate_number=plate_number,
        coupon_id=coupon_id,
        slot_number=slot_number,
        traffic_status=traffic_status,
        details=details,
        created_at=utc_now()
    ))


@router.get("/status", response_model=TrafficStatusResponse)
def get_traffic_status(
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    metrics = _compute_traffic_metrics(db)
    return TrafficStatusResponse(**metrics)


@router.post("/queue", response_model=TrafficQueueResponse)
def add_to_traffic_queue(
    req: TrafficQueueCreate,
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    lane = req.lane.strip().capitalize()
    if lane not in ("Entry", "Exit"):
        raise HTTPException(status_code=400, detail="Lane must be 'Entry' or 'Exit'.")

    plate = req.plate_number.strip().upper()
    coupon = req.coupon_id.strip().upper() if req.coupon_id else None
    now = utc_now()

    item = TrafficQueueItem(
        lane=lane,
        plate_number=plate,
        vehicle_type=req.vehicle_type,
        coupon_id=coupon,
        status="Waiting",
        handled_by=f"{operator.full_name} ({operator.role})",
        notes=req.notes,
        created_at=now,
        updated_at=now
    )
    db.add(item)
    db.flush()

    metrics = _compute_traffic_metrics(db)
    _record_guard_log(
        db, operator, "Queue Entry Added", f"{lane} Lane",
        f"Added '{plate}' ({req.vehicle_type}) to {lane} queue. Queue size: {metrics['entry_queue_count'] if lane == 'Entry' else metrics['exit_queue_count']}.",
        metrics["congestion_level"], plate_number=plate, coupon_id=coupon
    )
    if metrics["congestion_level"] == "Heavy Congestion":
        db.add(SecurityLog(
            event_type="Traffic Congestion Alert",
            details=f"{lane} Lane congestion detected ({plate}). Guard notified to maintain clear lanes.",
            severity="Warning",
            timestamp=now
        ))

    db.commit()
    db.refresh(item)
    return item


@router.post("/queue/{item_id}/action", response_model=TrafficQueueResponse)
def handle_queue_item(
    item_id: int,
    req: TrafficQueueActionRequest,
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    item = db.query(TrafficQueueItem).filter(TrafficQueueItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Queue item not found.")

    action = req.action.strip()
    if action not in ("Clear", "Divert to Side Area"):
        raise HTTPException(status_code=400, detail="Action must be 'Clear' or 'Divert to Side Area'.")

    item.status = "Cleared" if action == "Clear" else "Diverted to Side Area"
    item.handled_by = f"{operator.full_name} ({operator.role})"
    if req.notes:
        item.notes = (item.notes + " | " if item.notes else "") + req.notes
    item.updated_at = utc_now()

    db.flush()
    metrics = _compute_traffic_metrics(db)
    _record_guard_log(
        db, operator, "Lane Flow Control", f"{item.lane} Lane",
        f"Marked '{item.plate_number}' in {item.lane} queue as '{item.status}' to keep lane unblocked.",
        metrics["congestion_level"], plate_number=item.plate_number, coupon_id=item.coupon_id
    )

    db.commit()
    db.refresh(item)
    return item


@router.post("/lane-flow", response_model=TrafficStatusResponse)
def manage_lane_flow(
    req: TrafficLaneFlowRequest,
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    now = utc_now()
    changes = []

    if req.flow_mode:
        mode = req.flow_mode.strip()
        if mode not in ("Normal", "Heavy Traffic Express"):
            raise HTTPException(status_code=400, detail="flow_mode must be 'Normal' or 'Heavy Traffic Express'.")
        setting = db.query(SystemSetting).filter(SystemSetting.key == "traffic_flow_mode").first()
        if setting:
            setting.value = mode
        else:
            db.add(SystemSetting(key="traffic_flow_mode", value=mode, description="Traffic flow mode"))
        changes.append(f"Flow mode set to '{mode}'")

    if req.unblock_lanes:
        waiting_items = db.query(TrafficQueueItem).filter(TrafficQueueItem.status == "Waiting").all()
        diverted_cnt = 0
        for w in waiting_items:
            w.status = "Diverted to Side Area"
            w.handled_by = f"{operator.full_name} ({operator.role})"
            w.updated_at = now
            diverted_cnt += 1
        changes.append(f"Diverted {diverted_cnt} queued vehicle(s) to Side Area to keep lanes unblocked")

    db.flush()
    metrics = _compute_traffic_metrics(db)
    _record_guard_log(
        db, operator, "Traffic Flow Control", "Traffic Control",
        "; ".join(changes) if changes else "Traffic flow status checked.",
        metrics["congestion_level"]
    )

    db.commit()
    return TrafficStatusResponse(**_compute_traffic_metrics(db))


@router.get("/guard-activities", response_model=List[GuardActivityResponse])
def get_guard_activities(
    limit: int = 50,
    action_type: Optional[str] = None,
    operator: User = Depends(require_guard_or_admin),
    db: Session = Depends(get_db)
):
    query = db.query(GuardActivityLog)
    if action_type:
        query = query.filter(GuardActivityLog.action_type == action_type)
    return query.order_by(GuardActivityLog.created_at.desc()).limit(limit).all()
