import sys
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

import datetime
from fastapi import HTTPException
from app.database import SessionLocal, Base, engine
from app.seed import seed_database
from app.models import (
    User, ParkingSlot, Vehicle, AdvanceBooking, ParkingSession, Payment,
    EVStation, EVSession, HelmetInventory, HelmetRental, EmergencyReport,
    StaffMember, StaffDutyLog, CCTVCamera, SecurityLog, SystemSetting,
    TrafficQueueItem, GuardActivityLog, utc_now
)
from app.schemas import (
    UserRegisterRequest, UserLoginRequest, AdminSetupRequest,
    VehicleCreate, SlotCreate, SlotUpdate, BookingCreate,
    SessionCheckIn, SessionCheckOut, ExitVerifyRequest, SessionVerifyAction,
    TrafficQueueCreate, TrafficQueueActionRequest, TrafficLaneFlowRequest,
    PaymentCreate, EVReserveRequest, HelmetRentalRequest, EmergencyCreate, EmergencyUpdate,
    CameraCreate, StaffCreate, DutyCheckInRequest, DutyCheckOutRequest,
    SettingsBatchUpdate
)
import app.routes.traffic as traffic_routes
import app.routes.auth as auth_routes
import app.routes.users as users_routes
import app.routes.vehicles as vehicles_routes
import app.routes.slots as slots_routes
import app.routes.bookings as bookings_routes
import app.routes.sessions as sessions_routes
import app.routes.payments as payments_routes
import app.routes.ev_charging as ev_routes
import app.routes.helmets as helmets_routes
import app.routes.emergency as emergency_routes
import app.routes.security as security_routes
import app.routes.staff as staff_routes
import app.routes.settings as settings_routes
import app.routes.reports as reports_routes

class DummyResponse:
    def set_cookie(self, *args, **kwargs): pass
    def delete_cookie(self, *args, **kwargs): pass

def run_all_tests():
    print("=" * 60)
    print("STARTING SMART PARKING MANAGEMENT SYSTEM TEST SUITE")
    print("=" * 60)

    # 1. Initialize and Seed
    Base.metadata.create_all(bind=engine)
    seed_database()
    db = SessionLocal()

    # Retrieve default admin and user
    admin_user = db.query(User).filter(User.username == "admin").first()
    demo_user = db.query(User).filter(User.username == "johndoe").first()
    assert admin_user is not None and admin_user.role == "ADMIN", "Default admin must exist"
    assert demo_user is not None and demo_user.role == "USER", "Demo user must exist"
    print("[PASS] Initial database seed and default accounts verified.")

    # 2. Test User Registration & Role Enforcement
    test_uname = f"testuser_{int(datetime.datetime.now().timestamp())}"
    reg_req = UserRegisterRequest(
        username=test_uname,
        email=f"{test_uname}@test.com",
        full_name="Ananya Sharma",
        phone="+91 98765 12345",
        password="TestPassword@123"
    )
    reg_res = auth_routes.register_user(reg_req, DummyResponse(), db)
    assert reg_res.role == "USER", "New registrations MUST strictly receive role USER"
    assert reg_res.username == test_uname
    new_user = db.query(User).filter(User.id == reg_res.user_id).first()
    assert new_user.password_hash != "TestPassword@123", "Passwords must be securely hashed"
    print(f"[PASS] User registration successfully enforced USER role and password hashing.")

    # 3. Test Role Permissions: Non-admin calling admin endpoint
    from app.auth import require_admin
    try:
        require_admin(new_user)
        assert False, "Non-admin must not pass require_admin"
    except HTTPException as e:
        assert e.status_code == 403, "Expected 403 Forbidden for non-admin"
    assert require_admin(admin_user).id == admin_user.id, "Admin user must pass require_admin"
    print("[PASS] Role-based access control blocked non-admin access (403 Forbidden).")

    # 4. Test Vehicle Management
    veh_req = VehicleCreate(
        plate_number="DL 03 TC 9999",
        vehicle_type="Car",
        make_model="Honda City",
        color="Black"
    )
    veh_res = vehicles_routes.register_vehicle(veh_req, current_user=new_user, db=db)
    assert veh_res.plate_number == "DL 03 TC 9999"
    my_vehs = vehicles_routes.get_my_vehicles(current_user=new_user, db=db)
    assert any(v.plate_number == "DL 03 TC 9999" for v in my_vehs), "User vehicle must appear in my list"
    print("[PASS] Vehicle registration and private user vehicle listing verified.")

    # 5. Test Slot Management (Admin) & Availability
    new_slot_code = f"TEST-S-{int(datetime.datetime.now().timestamp()) % 1000}"
    slot_req = SlotCreate(
        slot_number=new_slot_code,
        floor="Floor 1",
        slot_type="Car",
        status="Available",
        hourly_rate=20.0
    )
    created_slot = slots_routes.create_slot(slot_req, admin=admin_user, db=db)
    assert created_slot.slot_number == new_slot_code
    assert created_slot.status == "Available"

    # Search & Filter slots
    filtered_slots = slots_routes.list_slots(floor="Floor 1", status="Available", db=db)
    assert any(s.slot_number == new_slot_code for s in filtered_slots)
    print(f"[PASS] Slot {new_slot_code} created and searchable via floor/status filters.")

    # 6. Test Advance Booking & Overlap Prevention
    now = datetime.datetime.now()
    start1 = now + datetime.timedelta(days=1, hours=2)
    end1 = start1 + datetime.timedelta(hours=2)

    book_req1 = BookingCreate(
        slot_id=created_slot.id,
        plate_number="DL 03 TC 9999",
        start_time=start1,
        end_time=end1,
        notes="Airport trip parking"
    )
    booking1 = bookings_routes.create_booking(book_req1, current_user=new_user, db=db)
    assert booking1.status == "Confirmed"
    assert booking1.estimated_amount == 40.0, f"Expected 40.0, got {booking1.estimated_amount}"
    print(f"[PASS] Advance booking created (Code: {booking1.booking_code}, Est: ₹{booking1.estimated_amount}).")

    # Test Double Booking / Overlap Prevention
    overlap_start = start1 + datetime.timedelta(minutes=30)
    overlap_end = end1 + datetime.timedelta(hours=1)
    overlap_req = BookingCreate(
        slot_id=created_slot.id,
        plate_number="KA 01 AB 1234",
        start_time=overlap_start,
        end_time=overlap_end,
        notes="Conflicting booking"
    )
    try:
        bookings_routes.create_booking(overlap_req, current_user=demo_user, db=db)
        assert False, "Overlapping booking must be rejected"
    except HTTPException as e:
        assert e.status_code == 400, "Expected 400 Bad Request on overlapping booking"
        print("[PASS] Overlapping reservation successfully blocked by double-booking prevention rule.")

    # 7. Test Vehicle Gate Entry & Exit Management
    target_slot = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-04", ParkingSlot.status == "Available").first()
    assert target_slot is not None, "Slot G-04 should be available"

    checkin_req = SessionCheckIn(
        slot_id=target_slot.id,
        plate_number="KA 01 AB 1234",
        vehicle_type="Car",
        notes="Standard arrival at gate 1"
    )
    session_res = sessions_routes.check_in_vehicle(checkin_req, admin=admin_user, db=db)
    assert session_res.status == "Active"
    db.refresh(target_slot)
    assert target_slot.status == "Occupied", "Slot must become Occupied on vehicle entry"
    print(f"[PASS] Vehicle KA 01 AB 1234 checked in. Slot {target_slot.slot_number} status updated to Occupied.")

    # Simulate Checkout: manually adjust entry_time to 2 hours ago
    db_session = db.query(ParkingSession).filter(ParkingSession.id == session_res.id).first()
    db_session.entry_time = utc_now() - datetime.timedelta(hours=2, minutes=10)
    db.commit()

    checkout_req = SessionCheckOut(payment_method="Credit Card", notes="Gate 1 exit counter")
    checkout_res = sessions_routes.check_out_vehicle(db_session.id, checkout_req, admin=admin_user, db=db)
    assert checkout_res.status == "Completed"
    assert checkout_res.duration_minutes >= 120
    assert checkout_res.total_amount > 0, "Fee must be calculated based on duration and hourly rate"
    db.refresh(target_slot)
    assert target_slot.status == "Available", "Slot must be restored to Available on checkout"

    # Verify payment transaction record created
    payment = db.query(Payment).filter(Payment.session_id == db_session.id).first()
    assert payment is not None, "Payment transaction must be automatically generated"
    assert payment.amount == checkout_res.total_amount
    assert payment.payment_method == "Credit Card"
    print(f"[PASS] Vehicle checked out. Duration: {checkout_res.duration_minutes}m, Billed: ₹{checkout_res.total_amount}. Slot restored to Available. Payment recorded.")

    # 8. Test EV Charging Station Reservation & Completion
    ev_station = db.query(EVStation).filter(EVStation.status == "Available").first()
    assert ev_station is not None, "An EV station must be available"

    reserve_req = EVReserveRequest(
        station_id=ev_station.id,
        plate_number="KA 01 AB 1234",
        estimated_hours=1.5
    )
    ev_session = ev_routes.reserve_station(reserve_req, current_user=demo_user, db=db)
    assert ev_session.status == "Charging"
    db.refresh(ev_station)
    assert ev_station.status == "Occupied", "EV station status must become Occupied"

    # Simulate charging elapsed time (45 mins)
    db_ev_session = db.query(EVSession).filter(EVSession.id == ev_session.id).first()
    db_ev_session.start_time = utc_now() - datetime.timedelta(minutes=45)
    db.commit()

    completed_ev = ev_routes.complete_charging(db_ev_session.id, current_user=demo_user, db=db)
    assert completed_ev.status == "Completed"
    assert completed_ev.energy_consumed_kwh > 0, "Energy consumed (kWh) must be calculated"
    assert completed_ev.total_amount > 0, "EV charging fee must be computed"
    db.refresh(ev_station)
    assert ev_station.status == "Available", "EV station must be freed"
    print(f"[PASS] EV charging completed: {completed_ev.energy_consumed_kwh} kWh consumed, Fee: ₹{completed_ev.total_amount}. Station status restored.")

    # 9. Test Helmet Rental Desk
    available_helmet = db.query(HelmetInventory).filter(HelmetInventory.status == "Available").first()
    assert available_helmet is not None, "A helmet must be available"

    rent_req = HelmetRentalRequest(helmet_id=available_helmet.id, notes="Rider requested medium helmet")
    rental_res = helmets_routes.request_helmet_rental(rent_req, current_user=new_user, db=db)
    assert rental_res.status == "Active"
    db.refresh(available_helmet)
    assert available_helmet.status == "Rented", "Helmet status must update to Rented"

    # Return helmet
    return_res = helmets_routes.return_helmet(rental_res.id, current_user=new_user, db=db)
    assert return_res.status == "Returned"
    db.refresh(available_helmet)
    assert available_helmet.status == "Available", "Helmet status must return to Available"
    print(f"[PASS] Helmet rental and return lifecycle verified. Fee settled: ₹{return_res.fee}.")

    # 10. Test Emergency Reporting & Admin Response Notes
    em_req = EmergencyCreate(
        reporter_name="Rohan Verma",
        reporter_phone="+91 98450 11223",
        report_type="Medical Emergency",
        location="Floor 1, Stairwell 2",
        vehicle_plate="KA 01 AB 1234",
        description="Driver experiencing acute dizziness near vehicle."
    )
    em_report = emergency_routes.submit_emergency_request(em_req, current_user=demo_user, db=db)
    assert em_report.status == "Reported"

    # Verify security alert generated
    sec_alert = db.query(SecurityLog).filter(SecurityLog.event_type == "Emergency Triggered").order_by(SecurityLog.id.desc()).first()
    assert sec_alert is not None and sec_alert.severity == "Critical", "Critical security alert must be generated"

    # Admin updates emergency status to Dispatched
    update_req = EmergencyUpdate(
        status="Dispatched",
        response_notes="Guard Priya Sharma dispatched with first aid kit and AED."
    )
    updated_em = emergency_routes.update_emergency_status(em_report.id, update_req, admin=admin_user, db=db)
    assert updated_em.status == "Dispatched"
    assert "Guard Priya Sharma dispatched" in updated_em.response_notes

    # Admin marks emergency Resolved
    resolve_req = EmergencyUpdate(status="Resolved", response_notes="Assistance rendered. Driver stabilized and escorted safely.")
    resolved_em = emergency_routes.update_emergency_status(em_report.id, resolve_req, admin=admin_user, db=db)
    assert resolved_em.status == "Resolved"
    assert resolved_em.resolved_at is not None
    print("[PASS] Emergency workflow verified: User report -> Critical security log -> Guard dispatch -> Resolution.")

    # 11. Test Staff & Guard Shift Duty Tracking
    staff_member = db.query(StaffMember).first()
    assert staff_member is not None, "Staff members must exist"

    # Close any open shift first
    active_shifts = db.query(StaffDutyLog).filter(StaffDutyLog.staff_id == staff_member.id, StaffDutyLog.duty_end.is_(None)).all()
    for s in active_shifts:
        s.duty_end = utc_now()
    db.commit()

    duty_req = DutyCheckInRequest(
        staff_id=staff_member.id,
        shift_name="Evening (14:00 - 22:00)",
        notes="Patrol radio and scanner issued"
    )
    duty_log = staff_routes.check_in_duty(duty_req, admin=admin_user, db=db)
    assert duty_log.duty_end is None
    db.refresh(staff_member)
    assert staff_member.status == "On Duty"

    # Check out duty
    co_req = DutyCheckOutRequest(notes="Patrol completed with no incidents")
    checked_out_log = staff_routes.check_out_duty(duty_log.id, co_req, admin=admin_user, db=db)
    assert checked_out_log.duty_end is not None
    db.refresh(staff_member)
    assert staff_member.status == "Off Duty"
    print(f"[PASS] Staff duty tracking verified: {staff_member.name} checked in and out for shift.")

    # 12. Test System Settings & Configurable Parking Rates
    settings_update = SettingsBatchUpdate(settings={
        "rate_car_hourly": "22.50",
        "rate_bike_hourly": "12.00",
        "rate_grace_period_mins": "20",
        "facility_name": "Metro Smart Parking Facility - Updated"
    })
    settings_routes.update_settings(settings_update, admin=admin_user, db=db)
    s_car = db.query(SystemSetting).filter(SystemSetting.key == "rate_car_hourly").first()
    assert s_car.value == "22.50", "Setting must update correctly"
    print("[PASS] System settings and configurable rates update verified.")

    # 13. Test Dashboard Stats & Summary Reports
    stats = reports_routes.get_dashboard_stats(admin=admin_user, db=db)
    assert stats.total_slots > 0
    assert stats.available_slots >= 0
    assert stats.total_revenue >= 0.0

    summary = reports_routes.get_reports_summary(admin=admin_user, db=db)
    assert "floor_occupancy" in summary
    assert "revenue_breakdown" in summary
    assert "payment_methods" in summary
    print(f"[PASS] Dashboard stats & reports verified. Total Slots: {stats.total_slots}, Occupancy breakdown computed.")

    # 14. Test Smooth Vehicle Entry, Exit, Coupon Generation & Number Plate Verification
    slot_a = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-02", ParkingSlot.status == "Available").first()
    slot_b = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-03", ParkingSlot.status == "Available").first()
    assert slot_a is not None and slot_b is not None, "Slots G-02 and G-03 should be available"

    # 14a. Normal entry -> unique coupon generated, slot Occupied, Verified
    norm_entry = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=slot_a.id, plate_number="MH 12 AB 4567", vehicle_type="Car", notes="Normal entry test"),
        admin=admin_user, db=db
    )
    assert norm_entry.coupon_id and norm_entry.coupon_id.startswith("CPN-")
    assert norm_entry.verification_status == "Verified"
    assert norm_entry.status == "Active"
    db.refresh(slot_a)
    assert slot_a.status == "Occupied"

    # 14b. Normal exit via Coupon ID + matching plate (space-insensitive match) -> Completed & slot freed
    norm_ses = db.query(ParkingSession).filter(ParkingSession.id == norm_entry.id).first()
    norm_ses.entry_time = utc_now() - datetime.timedelta(minutes=75)
    db.commit()

    norm_exit = sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=norm_entry.coupon_id, plate_number="MH12AB4567", payment_method="UPI / Online"),
        admin=admin_user, db=db
    )
    assert norm_exit.status == "Completed"
    assert norm_exit.verification_status == "Verified"
    assert norm_exit.total_amount > 0
    db.refresh(slot_a)
    assert slot_a.status == "Available"
    print(f"[PASS] Normal entry & coupon-verified exit passed (Coupon: {norm_entry.coupon_id}, Fee: ₹{norm_exit.total_amount}).")

    # 14c. Entry with unreadable/invalid plate -> Verification Required, Side Verification Area, slot NOT blocked
    bad_entry = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=slot_a.id, plate_number="KA ?? 99", vehicle_type="Car", notes="Muddy plate"),
        admin=admin_user, db=db
    )
    assert bad_entry.coupon_id and bad_entry.coupon_id != norm_entry.coupon_id
    assert bad_entry.status == "Verification Required"
    assert bad_entry.verification_status == "Verification Required"
    assert bad_entry.in_side_verification is True
    assert "Side Verification Area" in (bad_entry.verification_area or "")
    db.refresh(slot_a)
    assert slot_a.status == "Available", "Slot must remain Available so normal operations are not blocked"

    # Normal vehicle can still enter slot_a while bad_entry is in Side Verification Area
    unblocked_entry = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=slot_a.id, plate_number="KA 09 XY 8888", vehicle_type="Car"),
        admin=admin_user, db=db
    )
    assert unblocked_entry.status == "Active"
    db.refresh(slot_a)
    assert slot_a.status == "Occupied"

    # Staff approves bad_entry into slot_b with confirmed plate
    approved_entry = sessions_routes.verify_side_area_vehicle(
        bad_entry.id,
        SessionVerifyAction(
            action="Approve",
            corrected_plate_number="KA 05 CD 9900",
            slot_id=slot_b.id,
            verified_by="Vikram Singh (GRD-101)",
            notes="Verified physically via RC"
        ),
        admin=admin_user, db=db
    )
    assert approved_entry.status == "Active"
    assert approved_entry.verification_status == "Approved"
    assert approved_entry.plate_number == "KA 05 CD 9900"
    assert approved_entry.in_side_verification is False
    assert approved_entry.verified_by == "Vikram Singh (GRD-101)"
    db.refresh(slot_b)
    assert slot_b.status == "Occupied"
    print("[PASS] Entry unreadable plate -> Side Verification Area -> Unblocked normal entry -> Staff approval verified.")

    # 14d. Exit with number plate mismatch -> Verification Required, Side Verification Area, slot freed
    mismatch_exit = sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=unblocked_entry.coupon_id, plate_number="DL 99 ZZ 0000", payment_method="Cash"),
        admin=admin_user, db=db
    )
    assert mismatch_exit.status == "Verification Required"
    assert mismatch_exit.verification_status == "Verification Required"
    assert mismatch_exit.verification_stage == "Exit"
    assert mismatch_exit.in_side_verification is True
    assert mismatch_exit.exit_plate_number == "DL 99 ZZ 0000"
    db.refresh(slot_a)
    assert slot_a.status == "Available", "Slot must be freed when mismatched vehicle is moved to side exit verification area"

    # Queue check includes mismatch_exit
    queue_items = sessions_routes.get_verification_queue(admin=admin_user, db=db)
    assert any(q.id == mismatch_exit.id for q in queue_items)

    # Admin approves mismatched exit after checking driver ID
    approved_exit = sessions_routes.verify_side_area_vehicle(
        mismatch_exit.id,
        SessionVerifyAction(
            action="Approve",
            corrected_plate_number="KA 09 XY 8888",
            payment_method="Cash",
            verified_by="Facility Administrator (ADMIN)",
            notes="Driver presented valid RC and coupon"
        ),
        admin=admin_user, db=db
    )
    assert approved_exit.status == "Completed"
    assert approved_exit.verification_status == "Approved"
    assert approved_exit.in_side_verification is False

    # 14e. Exit with unreadable plate & staff Reject decision
    unreadable_exit = sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=approved_entry.coupon_id, plate_number="", plate_unreadable=True),
        admin=admin_user, db=db
    )
    assert unreadable_exit.status == "Verification Required"
    assert unreadable_exit.in_side_verification is True
    db.refresh(slot_b)
    assert slot_b.status == "Available"

    rejected_exit = sessions_routes.verify_side_area_vehicle(
        unreadable_exit.id,
        SessionVerifyAction(
            action="Reject",
            verified_by="Vikram Singh (GRD-101)",
            notes="Plate and ownership could not be verified"
        ),
        admin=admin_user, db=db
    )
    assert rejected_exit.status == "Rejected"
    assert rejected_exit.verification_status == "Rejected"
    assert rejected_exit.in_side_verification is False
    print("[PASS] Exit mismatch & unreadable plate -> Side Verification Area -> Staff Approve/Reject verified.")

    # 15. Test Security Guard Role, Guard Entry/Exit, Vehicle/Slot Verification & Traffic Management
    from app.auth import require_guard_or_admin
    guard_user = db.query(User).filter(User.username == "guard").first()
    assert guard_user is not None and guard_user.role == "GUARD", "Default guard user must exist"
    assert require_guard_or_admin(guard_user).id == guard_user.id
    try:
        require_admin(guard_user)
        assert False, "Guard must not pass admin-only require_admin"
    except HTTPException as e:
        assert e.status_code == 403

    g_login = auth_routes.login_guard(UserLoginRequest(username="guard", password="Guard@12345"), DummyResponse(), db)
    assert g_login.role == "GUARD"

    g_slot = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-05", ParkingSlot.status == "Available").first()
    assert g_slot is not None, "Slot G-05 must be available"

    # 15a. Vehicle details mismatch on entry (KA 01 AB 1234 is registered as Car, entering as Truck -> Verification Required)
    type_mismatch_entry = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=g_slot.id, plate_number="KA 01 AB 1234", vehicle_type="Truck"),
        admin=guard_user, db=db
    )
    assert type_mismatch_entry.status == "Verification Required"
    assert type_mismatch_entry.in_side_verification is True
    assert "does not match recorded vehicle details" in (type_mismatch_entry.verification_reason or "")
    db.refresh(g_slot)
    assert g_slot.status == "Available"

    # Duplicate pending verification for the same plate must be blocked
    try:
        sessions_routes.check_in_vehicle(
            SessionCheckIn(slot_id=g_slot.id, plate_number="KA 01 AB 1234", vehicle_type="Car"),
            admin=guard_user, db=db
        )
        assert False, "Duplicate pending verification record must be blocked"
    except HTTPException as e:
        assert e.status_code == 400

    # 15b. Approving original pending entry updates the SAME session & SAME coupon_id (no new coupon created)
    g_entry = sessions_routes.verify_side_area_vehicle(
        type_mismatch_entry.id,
        SessionVerifyAction(action="Approve", slot_id=g_slot.id, notes="Guard verified car entry"),
        admin=guard_user, db=db
    )
    assert g_entry.id == type_mismatch_entry.id
    assert g_entry.coupon_id == type_mismatch_entry.coupon_id
    assert g_entry.status == "Active" and g_entry.verification_status == "Approved"
    assert not any(q.id == g_entry.id for q in sessions_routes.get_verification_queue(admin=guard_user, db=db))
    db.refresh(g_slot)
    assert g_slot.status == "Occupied"

    # Duplicate entry while Active (even with unreadable flag) must be blocked without creating a new coupon
    try:
        sessions_routes.check_in_vehicle(
            SessionCheckIn(slot_id=g_slot.id, plate_number="KA01AB1234", vehicle_type="Car", plate_unreadable=True),
            admin=guard_user, db=db
        )
        assert False, "Duplicate entry for already-parked vehicle must be blocked"
    except HTTPException as e:
        assert e.status_code == 400

    # 15c. Guard exit with wrong assigned slot -> Verification Required & slot freed
    wrong_slot_exit = sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=g_entry.coupon_id, plate_number="KA 01 AB 1234", slot_number="G-01"),
        admin=guard_user, db=db
    )
    assert wrong_slot_exit.status == "Verification Required"
    assert "Assigned slot mismatch" in (wrong_slot_exit.verification_reason or "")
    db.refresh(g_slot)
    assert g_slot.status == "Available"

    # Guard approves in side verification
    g_exit_app = sessions_routes.verify_side_area_vehicle(
        wrong_slot_exit.id,
        SessionVerifyAction(action="Approve", payment_method="Cash", notes="Guard verified slot G-05"),
        admin=guard_user, db=db
    )
    assert g_exit_app.status == "Completed" and g_exit_app.verification_status == "Approved"

    # 15d. Normal Guard Exit verifying coupon + plate + assigned slot -> slot AVAILABLE
    g_entry2 = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=g_slot.id, plate_number="TN 09 BC 2468", vehicle_type="Car"),
        admin=guard_user, db=db
    )
    assert g_entry2.status == "Active"
    g_exit2 = sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=g_entry2.coupon_id, plate_number="TN 09 BC 2468", slot_number=g_slot.slot_number, payment_method="Cash"),
        admin=guard_user, db=db
    )
    assert g_exit2.status == "Completed" and g_exit2.exit_time is not None
    db.refresh(g_slot)
    assert g_slot.status == "Available", "Slot must become Available after guard exit checkout"

    # 15e. Traffic Management: queues, congestion alert, flow control, unblock lanes & guard activity logs
    tq_ids = []
    for idx, plate in enumerate(["KA 11 AA 1001", "KA 11 AA 1002", "KA 11 AA 1003"], start=1):
        q_item = traffic_routes.add_to_traffic_queue(
            TrafficQueueCreate(lane="Entry", plate_number=plate, vehicle_type="Car"),
            operator=guard_user, db=db
        )
        tq_ids.append(q_item.id)

    t_status = traffic_routes.get_traffic_status(operator=guard_user, db=db)
    assert t_status.entry_queue_count >= 3
    assert t_status.congestion_level == "Heavy Congestion"
    assert any("CONGESTION ALERT" in a for a in t_status.alerts)

    # Clear one item and unblock remaining via Side Area
    traffic_routes.handle_queue_item(tq_ids[0], TrafficQueueActionRequest(action="Clear"), operator=guard_user, db=db)
    unblocked = traffic_routes.manage_lane_flow(
        TrafficLaneFlowRequest(flow_mode="Heavy Traffic Express", unblock_lanes=True),
        operator=guard_user, db=db
    )
    assert unblocked.flow_mode == "Heavy Traffic Express"
    assert unblocked.entry_queue_count == 0

    # Reset flow mode back to Normal & verify GuardActivityLog recorded actions
    traffic_routes.manage_lane_flow(TrafficLaneFlowRequest(flow_mode="Normal", unblock_lanes=False), operator=guard_user, db=db)
    act_logs = traffic_routes.get_guard_activities(limit=20, operator=admin_user, db=db)
    assert any(a.guard_user_id == guard_user.id and a.action_type == "Vehicle Exit" for a in act_logs)
    print("[PASS] Security Guard role, entry/exit/slot/plate verification, traffic congestion & guard activity monitoring verified.")

    # 16. Test Indian Plate Validation, Emergency Reserved Slots, Booking Priority & User Privacy
    from app.plate_validator import validate_indian_plate

    # 16a. Valid & invalid Indian registration formats
    for valid_plate in ["KA 01 AB 1234", "DL 1C AA 1234", "22 BH 1234 AB", "MH 12 DE 1433", "TN 09 X 1234"]:
        ok, _ = validate_indian_plate(valid_plate)
        assert ok, f"Valid Indian plate '{valid_plate}' must pass"

    for invalid_plate in ["INVALID123", "XX 01 AB 1234", "KA 01 AB 123", "ABC1234", "UNREADABLE", "KA ?? 1234"]:
        ok, _ = validate_indian_plate(invalid_plate)
        assert not ok, f"Invalid Indian plate '{invalid_plate}' must fail"

    # INVALID123 at entry is never marked Verified (goes to Side Verification Area) and cannot be approved as Verified/Active
    # Note: if existing DB already has a pending INVALID123 record, check queue first; test with a fresh invalid plate 'INVALID999'
    slot_c = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-02", ParkingSlot.status == "Available").first()
    assert slot_c is not None
    inv_entry = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=slot_c.id, plate_number="INVALID999", vehicle_type="Car"),
        admin=guard_user, db=db
    )
    assert inv_entry.verification_status == "Verification Required" and inv_entry.in_side_verification is True
    try:
        sessions_routes.verify_side_area_vehicle(
            inv_entry.id,
            SessionVerifyAction(action="Approve", corrected_plate_number="INVALID999"),
            admin=guard_user, db=db
        )
        assert False, "Approving INVALID999 must be rejected"
    except HTTPException as e:
        assert e.status_code == 400
    rej_inv = sessions_routes.verify_side_area_vehicle(
        inv_entry.id,
        SessionVerifyAction(action="Reject", notes="Invalid plate format"),
        admin=guard_user, db=db
    )
    assert rej_inv.status == "Rejected" and rej_inv.in_side_verification is False
    assert not any(q.id == inv_entry.id for q in sessions_routes.get_verification_queue(admin=guard_user, db=db))
    try:
        sessions_routes.verify_exit_by_coupon(
            ExitVerifyRequest(coupon_id=inv_entry.coupon_id, plate_number="INVALID999"),
            admin=guard_user, db=db
        )
        assert False, "Rejected session must not continue to checkout"
    except HTTPException as e:
        assert e.status_code == 400

    # Vehicle registration rejects INVALID123
    try:
        vehicles_routes.register_vehicle(VehicleCreate(plate_number="INVALID123", vehicle_type="Car"), current_user=new_user, db=db)
        assert False, "Invalid plate must be rejected on vehicle registration"
    except HTTPException as e:
        assert e.status_code == 400
    print("[PASS] Indian number plate validation verified at registration, entry, side approval, and exit.")

    # 16b. Emergency Reserved Slots & Official Indian Contacts
    em_slot = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "EM-AMB-01").first()
    assert em_slot is not None and em_slot.is_emergency_only is True

    em_start = utc_now() + datetime.timedelta(minutes=5)
    em_end = em_start + datetime.timedelta(hours=2)

    # Ordinary vehicle cannot book emergency reserved slot
    try:
        bookings_routes.create_booking(
            BookingCreate(slot_id=em_slot.id, plate_number="KA 01 AB 1234", start_time=em_start, end_time=em_end, is_emergency=False),
            current_user=demo_user, db=db
        )
        assert False, "Ordinary vehicle must not book emergency reserved slot"
    except HTTPException as e:
        assert e.status_code == 403

    # Ordinary vehicle cannot check into emergency reserved slot
    try:
        sessions_routes.check_in_vehicle(
            SessionCheckIn(slot_id=em_slot.id, plate_number="MH 01 ZZ 1111", vehicle_type="Car", is_emergency=False),
            admin=guard_user, db=db
        )
        assert False, "Ordinary vehicle must not check into emergency reserved slot"
    except HTTPException as e:
        assert e.status_code == 403

    # Authorized Ambulance booking & priority check-in
    em_booking = bookings_routes.create_booking(
        BookingCreate(
            slot_id=em_slot.id, plate_number="KA 01 G 1080", start_time=em_start, end_time=em_end,
            is_emergency=True, emergency_service_type="Ambulance", authorization_code="AMB-108-BLR"
        ),
        current_user=demo_user, db=db
    )
    assert em_booking.is_emergency is True and em_booking.priority_level == "Critical Emergency"

    em_session = sessions_routes.check_in_vehicle(
        SessionCheckIn(
            slot_id=em_slot.id, plate_number="KA 01 G 1080", vehicle_type="Car",
            booking_id=em_booking.id, is_emergency=True, emergency_service_type="Ambulance"
        ),
        admin=guard_user, db=db
    )
    assert em_session.status == "Active" and em_session.is_emergency is True
    em_reserved_view = emergency_routes.get_emergency_reserved_slots(operator=admin_user, db=db)
    assert any(r["slot_number"] == "EM-AMB-01" and r["active_vehicle_plate"] == "KA 01 G 1080" for r in em_reserved_view)

    # Checkout emergency vehicle so slot restores to Available
    sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=em_session.coupon_id, plate_number="KA 01 G 1080", slot_number="EM-AMB-01"),
        admin=guard_user, db=db
    )
    db.refresh(em_slot)
    assert em_slot.status == "Available"

    em_info = emergency_routes.get_emergency_info(db=db)
    assert em_info["official_indian_contacts"]["national_erss"] == "112"
    assert em_info["official_indian_contacts"]["fire_brigade"] == "101"
    print("[PASS] Emergency reserved slots, priority parking/booking, and official Indian contacts verified.")

    # 16c. Advance Booking Priority & Cross-User Privacy
    prio_slot = db.query(ParkingSlot).filter(ParkingSlot.slot_number == "G-03", ParkingSlot.status == "Available").first()
    assert prio_slot is not None
    bk_start = utc_now() + datetime.timedelta(minutes=5)
    bk_end = bk_start + datetime.timedelta(hours=1)
    bk_prio = bookings_routes.create_booking(
        BookingCreate(slot_id=prio_slot.id, plate_number="DL 03 TC 9999", start_time=bk_start, end_time=bk_end),
        current_user=new_user, db=db
    )
    db.refresh(prio_slot)
    assert prio_slot.status == "Reserved"

    # Walk-in vehicle with different plate cannot steal reserved slot
    try:
        sessions_routes.check_in_vehicle(
            SessionCheckIn(slot_id=prio_slot.id, plate_number="KA 05 MM 3344", vehicle_type="Car"),
            admin=guard_user, db=db
        )
        assert False, "Walk-in vehicle must not steal confirmed advance-booked slot"
    except HTTPException as e:
        assert e.status_code == 400

    # Booked vehicle arrives and receives its reserved slot
    bk_session = sessions_routes.check_in_vehicle(
        SessionCheckIn(slot_id=prio_slot.id, plate_number="DL 03 TC 9999", vehicle_type="Car", booking_id=bk_prio.id),
        admin=guard_user, db=db
    )
    assert bk_session.status == "Active" and bk_session.user_id == new_user.id

    # Privacy: demo_user cannot read new_user's session, and demo_user's /my excludes new_user's coupon
    my_new_user_sessions = sessions_routes.get_my_sessions(current_user=new_user, db=db)
    assert any(s.coupon_id == bk_session.coupon_id for s in my_new_user_sessions)
    my_demo_sessions = sessions_routes.get_my_sessions(current_user=demo_user, db=db)
    assert not any(s.coupon_id == bk_session.coupon_id for s in my_demo_sessions)
    try:
        sessions_routes.get_session(bk_session.id, current_user=demo_user, db=db)
        assert False, "Other user must not access another user's session"
    except HTTPException as e:
        assert e.status_code == 403

    # Checkout bk_session and verify history remains accessible to owner & admin
    sessions_routes.verify_exit_by_coupon(
        ExitVerifyRequest(coupon_id=bk_session.coupon_id, plate_number="DL 03 TC 9999", slot_number=prio_slot.slot_number),
        admin=guard_user, db=db
    )
    hist_after_exit = sessions_routes.get_my_sessions(current_user=new_user, db=db)
    assert any(s.coupon_id == bk_session.coupon_id and s.status == "Completed" for s in hist_after_exit)
    admin_hist = sessions_routes.get_all_sessions(search=bk_session.coupon_id, admin=admin_user, db=db)
    assert len(admin_hist) == 1 and admin_hist[0].coupon_id == bk_session.coupon_id
    print("[PASS] Advance booking priority, user/admin coupon history retention, and cross-user privacy verified.")

    # Cleanup test sessions & payments created in Suite 14, 15 & 16
    for sid in [norm_entry.id, bad_entry.id, unblocked_entry.id, type_mismatch_entry.id, g_entry.id, g_entry2.id, inv_entry.id, em_session.id, bk_session.id]:
        for p in db.query(Payment).filter(Payment.session_id == sid).all():
            db.delete(p)
        ses_obj = db.query(ParkingSession).filter(ParkingSession.id == sid).first()
        if ses_obj:
            db.delete(ses_obj)
    for bid in [em_booking.id, bk_prio.id]:
        bk_obj = db.query(AdvanceBooking).filter(AdvanceBooking.id == bid).first()
        if bk_obj:
            db.delete(bk_obj)
    for qid in tq_ids:
        q_obj = db.query(TrafficQueueItem).filter(TrafficQueueItem.id == qid).first()
        if q_obj:
            db.delete(q_obj)
    db.query(GuardActivityLog).filter(GuardActivityLog.guard_user_id == guard_user.id).delete()

    # Cleanup test booking and slot
    b = db.query(AdvanceBooking).filter(AdvanceBooking.id == booking1.id).first()
    if b: db.delete(b)
    s = db.query(ParkingSlot).filter(ParkingSlot.id == created_slot.id).first()
    if s: db.delete(s)
    db.commit()
    db.close()

    print("=" * 60)
    print("ALL 16 VERIFICATION TEST SUITES PASSED FLAWLESSLY!")
    print("=" * 60)

if __name__ == "__main__":
    run_all_tests()
