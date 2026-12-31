import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Index
)
from sqlalchemy.orm import relationship
from app.database import Base

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    full_name = Column(String(100), nullable=False)
    phone = Column(String(30), nullable=True)
    password_hash = Column(String(255), nullable=False)
    salt = Column(String(64), nullable=False)
    role = Column(String(20), default="USER", nullable=False)  # USER, ADMIN
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    # Relationships
    vehicles = relationship("Vehicle", back_populates="owner", cascade="all, delete-orphan")
    tokens = relationship("SessionToken", back_populates="user", cascade="all, delete-orphan")
    bookings = relationship("AdvanceBooking", back_populates="user")
    sessions = relationship("ParkingSession", back_populates="user")
    payments = relationship("Payment", back_populates="user")
    ev_sessions = relationship("EVSession", back_populates="user")
    helmet_rentals = relationship("HelmetRental", back_populates="user")
    emergency_reports = relationship("EmergencyReport", back_populates="user")


class SessionToken(Base):
    __tablename__ = "session_tokens"

    id = Column(Integer, primary_key=True, index=True)
    token = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User", back_populates="tokens")


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    plate_number = Column(String(30), index=True, nullable=False)
    vehicle_type = Column(String(20), default="Car", nullable=False)  # Car, Bike, EV, Truck
    make_model = Column(String(100), nullable=True)
    color = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    owner = relationship("User", back_populates="vehicles")


class ParkingSlot(Base):
    __tablename__ = "parking_slots"

    id = Column(Integer, primary_key=True, index=True)
    slot_number = Column(String(20), unique=True, index=True, nullable=False)
    floor = Column(String(30), nullable=False, index=True)  # Ground, Floor 1, Floor 2, Basement
    slot_type = Column(String(20), default="Car", nullable=False, index=True)  # Car, Bike, EV, Truck, Emergency
    status = Column(String(20), default="Available", nullable=False, index=True)  # Available, Occupied, Reserved, Maintenance
    hourly_rate = Column(Float, nullable=True)  # If null, system default rate is used
    is_emergency_only = Column(Boolean, default=False, nullable=False)
    emergency_service_type = Column(String(50), nullable=True)  # Police, Ambulance, Fire Brigade, Authorized Emergency
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    bookings = relationship("AdvanceBooking", back_populates="slot")
    sessions = relationship("ParkingSession", back_populates="slot")


class AdvanceBooking(Base):
    __tablename__ = "advance_bookings"

    id = Column(Integer, primary_key=True, index=True)
    booking_code = Column(String(30), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    plate_number = Column(String(30), nullable=False)
    start_time = Column(DateTime, nullable=False, index=True)
    end_time = Column(DateTime, nullable=False, index=True)
    estimated_amount = Column(Float, default=0.0)
    status = Column(String(20), default="Pending", nullable=False, index=True)  # Pending, Confirmed, Cancelled, Completed
    is_emergency = Column(Boolean, default=False, nullable=False)
    emergency_service_type = Column(String(50), nullable=True)
    priority_level = Column(String(30), default="Normal", nullable=False)  # Normal, High Priority, Critical Emergency
    authorization_code = Column(String(50), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="bookings")
    slot = relationship("ParkingSlot", back_populates="bookings")
    vehicle = relationship("Vehicle")
    payments = relationship("Payment", back_populates="booking")


class ParkingSession(Base):
    __tablename__ = "parking_sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_code = Column(String(30), unique=True, index=True, nullable=False)
    coupon_id = Column(String(40), unique=True, index=True, nullable=True)
    slot_id = Column(Integer, ForeignKey("parking_slots.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    booking_id = Column(Integer, ForeignKey("advance_bookings.id"), nullable=True)
    plate_number = Column(String(30), nullable=False, index=True)
    exit_plate_number = Column(String(30), nullable=True)
    vehicle_type = Column(String(20), default="Car", nullable=False)
    entry_time = Column(DateTime, default=utc_now, nullable=False, index=True)
    exit_time = Column(DateTime, nullable=True, index=True)
    duration_minutes = Column(Integer, default=0)
    hourly_rate = Column(Float, default=20.0)
    total_amount = Column(Float, default=0.0)
    status = Column(String(30), default="Active", nullable=False, index=True)  # Active, Completed, Verification Required, Rejected
    payment_status = Column(String(20), default="Unpaid", nullable=False, index=True)  # Unpaid, Paid
    verification_status = Column(String(30), default="Verified", nullable=False, index=True)  # Verified, Verification Required, Approved, Rejected
    verification_stage = Column(String(20), nullable=True)  # Entry, Exit
    verification_area = Column(String(80), nullable=True)
    in_side_verification = Column(Boolean, default=False, nullable=False)
    verification_reason = Column(Text, nullable=True)
    verified_by = Column(String(100), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    verification_notes = Column(Text, nullable=True)
    entry_guard_name = Column(String(100), nullable=True)
    exit_guard_name = Column(String(100), nullable=True)
    is_emergency = Column(Boolean, default=False, nullable=False)
    emergency_service_type = Column(String(50), nullable=True)
    priority_level = Column(String(30), default="Normal", nullable=False)
    notes = Column(Text, nullable=True)

    slot = relationship("ParkingSlot", back_populates="sessions")
    user = relationship("User", back_populates="sessions")
    vehicle = relationship("Vehicle")
    booking = relationship("AdvanceBooking")
    payments = relationship("Payment", back_populates="session")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(String(50), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    session_id = Column(Integer, ForeignKey("parking_sessions.id"), nullable=True, index=True)
    booking_id = Column(Integer, ForeignKey("advance_bookings.id"), nullable=True, index=True)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(30), default="Cash", nullable=False)  # Cash, Credit Card, Debit Card, UPI, Wallet
    payment_status = Column(String(20), default="Paid", nullable=False, index=True)  # Paid, Pending, Refunded, Failed
    payment_type = Column(String(30), default="Parking", nullable=False)  # Parking, EV Charging, Helmet Rental
    paid_at = Column(DateTime, default=utc_now, nullable=False)
    notes = Column(Text, nullable=True)

    user = relationship("User", back_populates="payments")
    session = relationship("ParkingSession", back_populates="payments")
    booking = relationship("AdvanceBooking", back_populates="payments")


class EVStation(Base):
    __tablename__ = "ev_stations"

    id = Column(Integer, primary_key=True, index=True)
    station_code = Column(String(30), unique=True, index=True, nullable=False)
    name = Column(String(100), nullable=False)
    connector_type = Column(String(50), default="Type 2", nullable=False)  # Type 2, CCS2, CHAdeMO
    power_output_kw = Column(Float, default=22.0, nullable=False)
    floor = Column(String(30), default="Ground", nullable=False)
    status = Column(String(20), default="Available", nullable=False, index=True)  # Available, Occupied, Maintenance
    hourly_rate = Column(Float, default=25.0)
    is_active = Column(Boolean, default=True)

    sessions = relationship("EVSession", back_populates="station")


class EVSession(Base):
    __tablename__ = "ev_sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_code = Column(String(30), unique=True, index=True, nullable=False)
    station_id = Column(Integer, ForeignKey("ev_stations.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    vehicle_id = Column(Integer, ForeignKey("vehicles.id"), nullable=True)
    plate_number = Column(String(30), nullable=False)
    start_time = Column(DateTime, default=utc_now, nullable=False)
    end_time = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, default=0)
    energy_consumed_kwh = Column(Float, default=0.0)
    total_amount = Column(Float, default=0.0)
    status = Column(String(20), default="Charging", nullable=False, index=True)  # Reserved, Charging, Completed, Cancelled
    payment_status = Column(String(20), default="Unpaid", nullable=False)  # Unpaid, Paid

    station = relationship("EVStation", back_populates="sessions")
    user = relationship("User", back_populates="ev_sessions")
    vehicle = relationship("Vehicle")


class HelmetInventory(Base):
    __tablename__ = "helmet_inventories"

    id = Column(Integer, primary_key=True, index=True)
    helmet_code = Column(String(30), unique=True, index=True, nullable=False)
    size = Column(String(10), default="M", nullable=False)  # S, M, L, XL
    condition = Column(String(50), default="Good", nullable=False)  # Excellent, Good, Fair
    status = Column(String(20), default="Available", nullable=False, index=True)  # Available, Rented, Maintenance
    rental_price = Column(Float, default=15.0)

    rentals = relationship("HelmetRental", back_populates="helmet")


class HelmetRental(Base):
    __tablename__ = "helmet_rentals"

    id = Column(Integer, primary_key=True, index=True)
    rental_code = Column(String(30), unique=True, index=True, nullable=False)
    helmet_id = Column(Integer, ForeignKey("helmet_inventories.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    request_time = Column(DateTime, default=utc_now, nullable=False)
    rental_start = Column(DateTime, nullable=True)
    rental_end = Column(DateTime, nullable=True)
    fee = Column(Float, default=15.0)
    status = Column(String(20), default="Requested", nullable=False, index=True)  # Requested, Active, Returned, Cancelled
    payment_status = Column(String(20), default="Unpaid", nullable=False)  # Unpaid, Paid
    notes = Column(Text, nullable=True)

    helmet = relationship("HelmetInventory", back_populates="rentals")
    user = relationship("User", back_populates="helmet_rentals")


class EmergencyReport(Base):
    __tablename__ = "emergency_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    reporter_name = Column(String(100), nullable=False)
    reporter_phone = Column(String(30), nullable=False)
    report_type = Column(String(50), nullable=False)  # Medical Emergency, Accident, Fire Hazard, Security, Breakdown, Other
    location = Column(String(100), nullable=False)
    vehicle_plate = Column(String(30), nullable=True)
    description = Column(Text, nullable=False)
    status = Column(String(20), default="Reported", nullable=False, index=True)  # Reported, Investigating, Dispatched, Resolved
    response_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    resolved_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="emergency_reports")


class CCTVCamera(Base):
    __tablename__ = "cctv_cameras"

    id = Column(Integer, primary_key=True, index=True)
    camera_code = Column(String(30), unique=True, index=True, nullable=False)
    location = Column(String(100), nullable=False)
    floor = Column(String(30), nullable=False)
    status = Column(String(20), default="Active", nullable=False, index=True)  # Active, Offline, Maintenance
    coverage_area = Column(String(200), nullable=False)
    ip_address = Column(String(50), default="192.168.1.100")
    last_heartbeat = Column(DateTime, default=utc_now)

    logs = relationship("SecurityLog", back_populates="camera")


class SecurityLog(Base):
    __tablename__ = "security_logs"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cctv_cameras.id"), nullable=True, index=True)
    event_type = Column(String(50), nullable=False)  # Routine Check, Gate Access, Motion Detected, Unauthorized Entry, Emergency
    details = Column(Text, nullable=False)
    severity = Column(String(20), default="Info", nullable=False)  # Info, Warning, High, Critical
    timestamp = Column(DateTime, default=utc_now, nullable=False, index=True)

    camera = relationship("CCTVCamera", back_populates="logs")


class StaffMember(Base):
    __tablename__ = "staff_members"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    badge_number = Column(String(50), unique=True, index=True, nullable=False)
    role = Column(String(50), default="Security Guard", nullable=False)
    contact_number = Column(String(30), nullable=False)
    assigned_zone = Column(String(100), default="Ground Floor")
    status = Column(String(20), default="On Duty", nullable=False, index=True)  # On Duty, Off Duty, On Break

    duty_logs = relationship("StaffDutyLog", back_populates="staff", cascade="all, delete-orphan")


class StaffDutyLog(Base):
    __tablename__ = "staff_duty_logs"

    id = Column(Integer, primary_key=True, index=True)
    staff_id = Column(Integer, ForeignKey("staff_members.id", ondelete="CASCADE"), nullable=False, index=True)
    duty_start = Column(DateTime, default=utc_now, nullable=False, index=True)
    duty_end = Column(DateTime, nullable=True)
    shift_name = Column(String(50), default="Morning (06:00 - 14:00)", nullable=False)
    notes = Column(Text, nullable=True)

    staff = relationship("StaffMember", back_populates="duty_logs")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(50), unique=True, index=True, nullable=False)
    value = Column(String(255), nullable=False)
    description = Column(String(255), nullable=True)


class TrafficQueueItem(Base):
    __tablename__ = "traffic_queue"

    id = Column(Integer, primary_key=True, index=True)
    lane = Column(String(20), nullable=False, index=True)  # Entry, Exit
    plate_number = Column(String(30), nullable=False, index=True)
    vehicle_type = Column(String(20), default="Car", nullable=False)
    coupon_id = Column(String(40), nullable=True)
    status = Column(String(30), default="Waiting", nullable=False, index=True)  # Waiting, Cleared, Diverted to Side Area
    handled_by = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime, default=utc_now, nullable=False)


class GuardActivityLog(Base):
    __tablename__ = "guard_activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    guard_user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    guard_name = Column(String(100), nullable=False)
    action_type = Column(String(50), nullable=False, index=True)
    lane = Column(String(40), default="Entry Lane", nullable=False)
    plate_number = Column(String(30), nullable=True)
    coupon_id = Column(String(40), nullable=True)
    slot_number = Column(String(20), nullable=True)
    traffic_status = Column(String(30), default="Normal", nullable=False)
    details = Column(Text, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
