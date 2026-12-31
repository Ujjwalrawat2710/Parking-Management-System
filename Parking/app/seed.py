import datetime
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import SessionLocal, Base, engine
from app.models import (
    User, Vehicle, ParkingSlot, EVStation, HelmetInventory,
    CCTVCamera, SecurityLog, StaffMember, StaffDutyLog, SystemSetting,
    EmergencyReport, ParkingSession, AdvanceBooking, utc_now
)
from app.auth import hash_password
from app.config import DEFAULT_RATES
from app.plate_validator import normalize_plate, validate_indian_plate, UNREADABLE_PLATE_TOKENS

def ensure_parking_session_columns():
    """Safely add new columns to existing SQLite tables without losing data."""
    table_migrations = {
        "parking_sessions": [
            ("coupon_id", "VARCHAR(40)"),
            ("exit_plate_number", "VARCHAR(30)"),
            ("verification_status", "VARCHAR(30) NOT NULL DEFAULT 'Verified'"),
            ("verification_stage", "VARCHAR(20)"),
            ("verification_area", "VARCHAR(80)"),
            ("in_side_verification", "BOOLEAN NOT NULL DEFAULT 0"),
            ("verification_reason", "TEXT"),
            ("verified_by", "VARCHAR(100)"),
            ("verified_at", "DATETIME"),
            ("verification_notes", "TEXT"),
            ("entry_guard_name", "VARCHAR(100)"),
            ("exit_guard_name", "VARCHAR(100)"),
            ("is_emergency", "BOOLEAN NOT NULL DEFAULT 0"),
            ("emergency_service_type", "VARCHAR(50)"),
            ("priority_level", "VARCHAR(30) NOT NULL DEFAULT 'Normal'"),
        ],
        "parking_slots": [
            ("is_emergency_only", "BOOLEAN NOT NULL DEFAULT 0"),
            ("emergency_service_type", "VARCHAR(50)"),
        ],
        "advance_bookings": [
            ("is_emergency", "BOOLEAN NOT NULL DEFAULT 0"),
            ("emergency_service_type", "VARCHAR(50)"),
            ("priority_level", "VARCHAR(30) NOT NULL DEFAULT 'Normal'"),
            ("authorization_code", "VARCHAR(50)"),
        ],
    }
    with engine.begin() as conn:
        for table_name, cols in table_migrations.items():
            existing_cols = {
                row[1]
                for row in conn.execute(text(f"PRAGMA table_info({table_name})")).fetchall()
            }
            for col_name, col_def in cols:
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_def}"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_parking_sessions_coupon_id ON parking_sessions (coupon_id)"))

def seed_database():
    Base.metadata.create_all(bind=engine)
    ensure_parking_session_columns()
    db: Session = SessionLocal()

    try:
        # 1. System Settings
        for key, val in DEFAULT_RATES.items():
            existing = db.query(SystemSetting).filter(SystemSetting.key == key).first()
            if not existing:
                desc = key.replace("_", " ").title()
                db.add(SystemSetting(key=key, value=str(val), description=desc))
            elif existing and ("+1" in str(existing.value) or "911" in str(existing.value)):
                existing.value = str(val)
        db.commit()

        # 2. Default Admin User if no admin exists
        admin = db.query(User).filter(User.role == "ADMIN").first()
        if not admin:
            pwd_hash, salt = hash_password("Admin@12345")
            admin = User(
                username="admin",
                email="admin@smartparking.facility",
                full_name="Facility Administrator",
                phone="+91 98450 12345",
                password_hash=pwd_hash,
                salt=salt,
                role="ADMIN",
                is_active=True
            )
            db.add(admin)
            db.commit()
            print("[Seed] Created default admin: admin / Admin@12345")
        elif admin and admin.phone and "+1" in admin.phone:
            admin.phone = "+91 98450 12345"
            db.commit()

        # 2b. Default Security Guard / Attendant User
        guard = db.query(User).filter(User.username == "guard").first()
        if not guard:
            pwd_hash, salt = hash_password("Guard@12345")
            guard = User(
                username="guard",
                email="guard@smartparking.facility",
                full_name="Vikram Singh (Security Guard)",
                phone="+91 98201 11001",
                password_hash=pwd_hash,
                salt=salt,
                role="GUARD",
                is_active=True
            )
            db.add(guard)
            db.commit()
            print("[Seed] Created default security guard: guard / Guard@12345")

        # 2c. Default Traffic Flow Mode Setting
        if not db.query(SystemSetting).filter(SystemSetting.key == "traffic_flow_mode").first():
            db.add(SystemSetting(
                key="traffic_flow_mode",
                value="Normal",
                description="Current gate traffic flow mode (Normal / Heavy Traffic Express)"
            ))
            db.commit()

        # 3. Default Demo User
        user = db.query(User).filter(User.username == "johndoe").first()
        if not user:
            pwd_hash, salt = hash_password("User@12345")
            user = User(
                username="johndoe",
                email="rajesh.sharma@example.com",
                full_name="Rajesh Sharma",
                phone="+91 98765 43210",
                password_hash=pwd_hash,
                salt=salt,
                role="USER",
                is_active=True
            )
            db.add(user)
            db.commit()

            # Add vehicle for demo user
            v = Vehicle(
                user_id=user.id,
                plate_number="KA 01 AB 1234",
                vehicle_type="Car",
                make_model="Hyundai Creta",
                color="Silver Metallic"
            )
            db.add(v)
            db.commit()
            print("[Seed] Created demo user: johndoe / User@12345 with vehicle KA 01 AB 1234")
        elif user:
            if user.phone and "+1" in user.phone:
                user.phone = "+91 98765 43210"
                user.full_name = "Rajesh Sharma"
                user.email = "rajesh.sharma@example.com"
                db.commit()
            # Ensure johndoe has at least one registered vehicle
            existing_v = db.query(Vehicle).filter(Vehicle.user_id == user.id).first()
            if not existing_v:
                v = Vehicle(
                    user_id=user.id,
                    plate_number="KA 01 AB 1234",
                    vehicle_type="Car",
                    make_model="Hyundai Creta",
                    color="Silver Metallic"
                )
                db.add(v)
                db.commit()

        # 4. Parking Slots
        if db.query(ParkingSlot).count() == 0:
            slots_data = [
                # Ground Floor
                ("G-01", "Ground", "Car", 20.0, "Available"),
                ("G-02", "Ground", "Car", 20.0, "Available"),
                ("G-03", "Ground", "Car", 20.0, "Available"),
                ("G-04", "Ground", "Car", 20.0, "Available"),
                ("G-05", "Ground", "Car", 20.0, "Available"),
                ("G-06", "Ground", "Bike", 10.0, "Available"),
                ("G-07", "Ground", "Bike", 10.0, "Available"),
                ("G-08", "Ground", "Bike", 10.0, "Available"),
                ("G-09", "Ground", "EV", 25.0, "Available"),
                ("G-10", "Ground", "EV", 25.0, "Available"),
                # Floor 1
                ("F1-01", "Floor 1", "Car", 20.0, "Available"),
                ("F1-02", "Floor 1", "Car", 20.0, "Available"),
                ("F1-03", "Floor 1", "Car", 20.0, "Available"),
                ("F1-04", "Floor 1", "Car", 20.0, "Available"),
                ("F1-05", "Floor 1", "Car", 20.0, "Available"),
                ("F1-06", "Floor 1", "Bike", 10.0, "Available"),
                ("F1-07", "Floor 1", "Bike", 10.0, "Available"),
                ("F1-08", "Floor 1", "EV", 25.0, "Available"),
                # Floor 2
                ("F2-01", "Floor 2", "Car", 20.0, "Available"),
                ("F2-02", "Floor 2", "Car", 20.0, "Available"),
                ("F2-03", "Floor 2", "Car", 20.0, "Available"),
                ("F2-04", "Floor 2", "Truck", 40.0, "Available"),
                ("F2-05", "Floor 2", "Truck", 40.0, "Available"),
                # Basement
                ("B1-01", "Basement", "Car", 20.0, "Available"),
                ("B1-02", "Basement", "Car", 20.0, "Available"),
                ("B1-03", "Basement", "EV", 25.0, "Available"),
                ("B1-04", "Basement", "EV", 25.0, "Available"),
            ]
            for num, flr, stype, rate, status in slots_data:
                db.add(ParkingSlot(
                    slot_number=num,
                    floor=flr,
                    slot_type=stype,
                    hourly_rate=rate,
                    status=status,
                    is_active=True
                ))
            db.commit()
            print("[Seed] Seeded 27 parking slots across Ground, Floor 1, Floor 2, and Basement.")

        # 4b. Dedicated Emergency Reserved Parking Slots (Police, Ambulance, Fire Brigade, Authorized Emergency)
        emergency_slots = [
            ("EM-POL-01", "Ground", "Emergency", 0.0, "Available", "Police"),
            ("EM-AMB-01", "Ground", "Emergency", 0.0, "Available", "Ambulance"),
            ("EM-FIR-01", "Ground", "Emergency", 0.0, "Available", "Fire Brigade"),
            ("EM-GEN-01", "Ground", "Emergency", 0.0, "Available", "Authorized Emergency"),
        ]
        added_em = 0
        for num, flr, stype, rate, status, svc in emergency_slots:
            if not db.query(ParkingSlot).filter(ParkingSlot.slot_number == num).first():
                db.add(ParkingSlot(
                    slot_number=num,
                    floor=flr,
                    slot_type=stype,
                    hourly_rate=rate,
                    status=status,
                    is_emergency_only=True,
                    emergency_service_type=svc,
                    is_active=True
                ))
                added_em += 1
        if added_em:
            db.commit()
            print(f"[Seed] Seeded {added_em} dedicated emergency reserved parking slots.")

        # 5. EV Charging Stations
        if db.query(EVStation).count() == 0:
            ev_data = [
                ("EV-ST-1", "Ground East Fast Charger", "CCS2", 50.0, "Ground", 25.0, "Available"),
                ("EV-ST-2", "Ground West Standard Bay", "Type 2", 22.0, "Ground", 20.0, "Available"),
                ("EV-ST-3", "Basement High-Speed Unit A", "CCS2", 60.0, "Basement", 30.0, "Available"),
                ("EV-ST-4", "Floor 1 Green Charger", "Type 2", 22.0, "Floor 1", 20.0, "Available"),
            ]
            for code, name, conn, pwr, flr, rate, st in ev_data:
                db.add(EVStation(
                    station_code=code,
                    name=name,
                    connector_type=conn,
                    power_output_kw=pwr,
                    floor=flr,
                    hourly_rate=rate,
                    status=st,
                    is_active=True
                ))
            db.commit()
            print("[Seed] Seeded 4 EV charging stations.")

        # 6. Helmets
        if db.query(HelmetInventory).count() == 0:
            helmets = [
                ("HLM-01", "M", "Excellent", "Available", 15.0),
                ("HLM-02", "L", "Excellent", "Available", 15.0),
                ("HLM-03", "S", "Good", "Available", 15.0),
                ("HLM-04", "XL", "Good", "Available", 15.0),
                ("HLM-05", "M", "Good", "Available", 15.0),
                ("HLM-06", "L", "Excellent", "Available", 15.0),
            ]
            for code, size, cond, st, price in helmets:
                db.add(HelmetInventory(
                    helmet_code=code,
                    size=size,
                    condition=cond,
                    status=st,
                    rental_price=price
                ))
            db.commit()
            print("[Seed] Seeded helmet inventory.")

        # 7. CCTV Cameras
        if db.query(CCTVCamera).count() == 0:
            cams = [
                ("CAM-G-01", "Ground Floor - Entry Boom Barrier", "Ground", "Active", "Entry Lane & ANPR Scanner", "192.168.1.101"),
                ("CAM-G-02", "Ground Floor - Exit Gate & Payment Booth", "Ground", "Active", "Exit Lane & Pay Station", "192.168.1.102"),
                ("CAM-F1-01", "Floor 1 - Main Concourse & Ramps", "Floor 1", "Active", "Floor 1 Parking Bays F1-01 to F1-08", "192.168.1.103"),
                ("CAM-F2-01", "Floor 2 - Truck & Large Vehicle Zone", "Floor 2", "Active", "Floor 2 Loading Bays & Slots", "192.168.1.104"),
                ("CAM-B1-01", "Basement - EV Fast Charging Bay", "Basement", "Active", "Basement Chargers EV-ST-3 & B1 Slots", "192.168.1.105"),
            ]
            for code, loc, flr, st, cov, ip in cams:
                cam = CCTVCamera(
                    camera_code=code,
                    location=loc,
                    floor=flr,
                    status=st,
                    coverage_area=cov,
                    ip_address=ip,
                    last_heartbeat=utc_now()
                )
                db.add(cam)
            db.commit()

            # Seed sample security logs
            cam1 = db.query(CCTVCamera).filter(CCTVCamera.camera_code == "CAM-G-01").first()
            if cam1:
                db.add(SecurityLog(
                    camera_id=cam1.id,
                    event_type="Gate Passed",
                    details="Automated barrier cycle completed normally. Clear entry passage.",
                    severity="Info",
                    timestamp=utc_now() - datetime.timedelta(minutes=15)
                ))
                db.add(SecurityLog(
                    camera_id=cam1.id,
                    event_type="Routine Check",
                    details="Operational camera self-diagnostic passed. 1080p stream stable.",
                    severity="Info",
                    timestamp=utc_now() - datetime.timedelta(minutes=5)
                ))
                db.commit()
            print("[Seed] Seeded CCTV cameras and logs.")

        # 8. Staff and Guards
        if db.query(StaffMember).count() == 0:
            staff_list = [
                ("Vikram Singh", "GRD-101", "Security Guard", "+91 98201 11001", "Ground Floor & Entry Gate", "On Duty"),
                ("Priya Sharma", "GRD-102", "Security Guard", "+91 98201 11002", "Floor 1 & 2 Patrol", "On Duty"),
                ("Amit Patel", "GRD-103", "Security Guard", "+91 98201 11003", "Basement & EV Area", "On Duty"),
                ("Sunita Rao", "ATT-201", "Parking Attendant", "+91 98201 11004", "Payment Booth B1", "On Duty"),
            ]
            for name, badge, role, contact, zone, st in staff_list:
                member = StaffMember(
                    name=name,
                    badge_number=badge,
                    role=role,
                    contact_number=contact,
                    assigned_zone=zone,
                    status=st
                )
                db.add(member)
                db.flush()
                # Add active duty log
                db.add(StaffDutyLog(
                    staff_id=member.id,
                    duty_start=utc_now() - datetime.timedelta(hours=2),
                    shift_name="Morning (06:00 - 14:00)",
                    notes="Shift initiated on schedule. Patrol equipment inspected."
                ))
            db.commit()
            print("[Seed] Seeded staff members and active duty logs.")

        # 9. Update existing database records to Indian standards
        staff_map = {
            1: ("Vikram Singh", "+91 98201 11001", "Ground Floor & Entry Gate"),
            2: ("Priya Sharma", "+91 98201 11002", "Floor 1 & 2 Patrol"),
            3: ("Amit Patel", "+91 98201 11003", "Basement & EV Area"),
            4: ("Sunita Rao", "+91 98201 11004", "Payment Booth B1"),
        }
        for s in db.query(StaffMember).all():
            if s.id in staff_map:
                s_name, s_contact, s_zone = staff_map[s.id]
                s.name = s_name
                s.contact_number = s_contact
                s.assigned_zone = s_zone
            elif s.contact_number and "+1" in s.contact_number:
                s.contact_number = f"+91 98201 {11000 + (s.id % 900):04d}"
        
        for u in db.query(User).all():
            if u.phone and "+1" in u.phone:
                u.phone = "+91 98765 12345"
            if u.full_name == "Alice Smith":
                u.full_name = "Ananya Sharma"

        for e in db.query(EmergencyReport).all():
            if e.reporter_phone and "+1" in e.reporter_phone:
                e.reporter_name = "Rohan Verma"
                e.reporter_phone = "+91 98450 11223"
            if e.vehicle_plate and "-" in e.vehicle_plate:
                e.vehicle_plate = e.vehicle_plate.replace("-", " ")

        for veh in db.query(Vehicle).all():
            if "-" in veh.plate_number:
                veh.plate_number = veh.plate_number.replace("-", " ")

        for ses in db.query(ParkingSession).all():
            if "-" in ses.plate_number:
                ses.plate_number = ses.plate_number.replace("-", " ")
            if not ses.coupon_id:
                ses.coupon_id = f"CPN-LEGACY-{ses.id:05d}"

        for bk in db.query(AdvanceBooking).all():
            if "-" in bk.plate_number:
                bk.plate_number = bk.plate_number.replace("-", " ")

        db.commit()
        reconcile_anomalous_sessions(db)

    finally:
        db.close()

def reconcile_anomalous_sessions(db: Session):
    """Safely reconcile legacy/duplicate/invalid-plate active or pending sessions without deleting parking history."""
    # 1. Deduplicate multiple Active sessions for the same normalized plate
    seen_active = {}
    for s in db.query(ParkingSession).filter(ParkingSession.status == "Active").order_by(ParkingSession.id.asc()).all():
        norm = normalize_plate(s.plate_number)
        if norm in seen_active:
            s.status = "Rejected"
            s.verification_status = "Rejected"
            s.in_side_verification = False
            s.verification_area = None
            s.verification_notes = "Closed duplicate active session safely."
        else:
            seen_active[norm] = s

    # 2. Ensure no Active session with an invalid Indian plate shows as Verified
    pending_plates = {
        normalize_plate(p.plate_number)
        for p in db.query(ParkingSession).filter(
            ParkingSession.status == "Verification Required",
            ParkingSession.in_side_verification == True
        ).all()
        if normalize_plate(p.plate_number) and normalize_plate(p.plate_number) not in UNREADABLE_PLATE_TOKENS
    }
    for s in db.query(ParkingSession).filter(ParkingSession.status == "Active").order_by(ParkingSession.id.asc()).all():
        ok, reason = validate_indian_plate(s.plate_number)
        if not ok and s.verification_status != "Approved":
            norm = normalize_plate(s.plate_number)
            if norm in pending_plates:
                s.status = "Rejected"
                s.verification_status = "Rejected"
                s.in_side_verification = False
                s.verification_area = None
                s.verification_notes = "Superseded invalid-plate test record; slot released."
            else:
                s.status = "Verification Required"
                s.verification_status = "Verification Required"
                s.verification_stage = s.verification_stage or "Entry"
                s.in_side_verification = True
                s.verification_area = "Side Verification Area - Entry Gate"
                s.verification_reason = reason
                pending_plates.add(norm)

    db.flush()

    # 3. Close pending Verification Required records when vehicle already has an Active session,
    #    and keep at most one pending record per non-unreadable normalized plate.
    active_norms = {
        normalize_plate(s.plate_number)
        for s in db.query(ParkingSession).filter(ParkingSession.status == "Active").all()
    }
    kept_pending = set()
    pending_rows = db.query(ParkingSession).filter(
        ParkingSession.status == "Verification Required",
        ParkingSession.in_side_verification == True
    ).order_by(ParkingSession.id.desc()).all()

    for p in pending_rows:
        norm = normalize_plate(p.plate_number)
        if not norm or norm in UNREADABLE_PLATE_TOKENS:
            continue
        if norm in active_norms:
            p.status = "Rejected"
            p.verification_status = "Rejected"
            p.in_side_verification = False
            p.verification_area = None
            p.verification_notes = "Closed duplicate pending verification record (vehicle already has an active session)."
        elif norm in kept_pending:
            p.status = "Rejected"
            p.verification_status = "Rejected"
            p.in_side_verification = False
            p.verification_area = None
            p.verification_notes = "Closed duplicate pending verification record."
        else:
            kept_pending.add(norm)

    db.flush()

    # 4. Sync Occupied slot status with remaining Active sessions
    active_slot_ids = {
        s.slot_id for s in db.query(ParkingSession).filter(ParkingSession.status == "Active").all()
    }
    for sl in db.query(ParkingSlot).filter(ParkingSlot.status == "Occupied").all():
        if sl.id not in active_slot_ids:
            sl.status = "Available"

    db.commit()

if __name__ == "__main__":
    seed_database()
