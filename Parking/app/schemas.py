import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr, Field

# ----------------- User & Auth -----------------
class UserRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    phone: Optional[str] = None
    password: str = Field(..., min_length=6)

class UserLoginRequest(BaseModel):
    username: str
    password: str

class AdminSetupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., max_length=100)
    full_name: str = Field(..., min_length=2, max_length=100)
    phone: Optional[str] = None
    password: str = Field(..., min_length=6)
    setup_key: Optional[str] = None

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    phone: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    token: str
    role: str
    username: str
    full_name: str
    user_id: int

class UserStatusUpdate(BaseModel):
    is_active: bool

# ----------------- Vehicles -----------------
class VehicleCreate(BaseModel):
    plate_number: str = Field(..., min_length=2, max_length=30)
    vehicle_type: str = Field(default="Car")  # Car, Bike, EV, Truck
    make_model: Optional[str] = None
    color: Optional[str] = None

class VehicleResponse(BaseModel):
    id: int
    user_id: int
    plate_number: str
    vehicle_type: str
    make_model: Optional[str] = None
    color: Optional[str] = None
    created_at: datetime.datetime

    class Config:
        from_attributes = True

# ----------------- Parking Slots -----------------
class SlotCreate(BaseModel):
    slot_number: str = Field(..., min_length=1, max_length=20)
    floor: str = Field(..., min_length=1, max_length=30)
    slot_type: str = Field(default="Car")  # Car, Bike, EV, Truck, Emergency
    status: str = Field(default="Available")  # Available, Occupied, Reserved, Maintenance
    hourly_rate: Optional[float] = None
    is_emergency_only: bool = False
    emergency_service_type: Optional[str] = None
    is_active: bool = True

class SlotUpdate(BaseModel):
    floor: Optional[str] = None
    slot_type: Optional[str] = None
    status: Optional[str] = None
    hourly_rate: Optional[float] = None
    is_emergency_only: Optional[bool] = None
    emergency_service_type: Optional[str] = None
    is_active: Optional[bool] = None

class SlotResponse(BaseModel):
    id: int
    slot_number: str
    floor: str
    slot_type: str
    status: str
    hourly_rate: Optional[float] = None
    is_emergency_only: bool = False
    emergency_service_type: Optional[str] = None
    is_active: bool
    created_at: datetime.datetime

    class Config:
        from_attributes = True

# ----------------- Advance Bookings -----------------
class BookingCreate(BaseModel):
    slot_id: int
    vehicle_id: Optional[int] = None
    plate_number: str = Field(..., min_length=2, max_length=30)
    start_time: datetime.datetime
    end_time: datetime.datetime
    is_emergency: bool = False
    emergency_service_type: Optional[str] = None
    authorization_code: Optional[str] = None
    notes: Optional[str] = None

class BookingStatusUpdate(BaseModel):
    status: str  # Pending, Confirmed, Cancelled, Completed

class BookingResponse(BaseModel):
    id: int
    booking_code: str
    user_id: int
    slot_id: int
    vehicle_id: Optional[int] = None
    plate_number: str
    start_time: datetime.datetime
    end_time: datetime.datetime
    estimated_amount: float
    status: str
    is_emergency: bool = False
    emergency_service_type: Optional[str] = None
    priority_level: str = "Normal"
    authorization_code: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime.datetime
    slot_number: Optional[str] = None
    slot_floor: Optional[str] = None
    user_full_name: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- Parking Sessions -----------------
class SessionCheckIn(BaseModel):
    slot_id: int
    plate_number: str = Field(default="", max_length=30)
    vehicle_type: str = "Car"
    booking_id: Optional[int] = None
    user_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    is_emergency: bool = False
    emergency_service_type: Optional[str] = None
    authorization_code: Optional[str] = None
    notes: Optional[str] = None
    plate_unreadable: bool = False

class SessionCheckOut(BaseModel):
    payment_method: str = "Cash"  # Cash, Credit Card, Debit Card, UPI, Wallet
    notes: Optional[str] = None
    coupon_id: Optional[str] = None
    exit_plate_number: Optional[str] = None
    slot_number: Optional[str] = None
    plate_unreadable: bool = False

class ExitVerifyRequest(BaseModel):
    coupon_id: str = Field(..., min_length=1, max_length=40)
    plate_number: str = Field(default="", max_length=30)
    slot_number: Optional[str] = None
    payment_method: str = "Cash"
    notes: Optional[str] = None
    plate_unreadable: bool = False

class SessionVerifyAction(BaseModel):
    action: str  # Approve, Reject
    corrected_plate_number: Optional[str] = None
    slot_id: Optional[int] = None
    payment_method: str = "Cash"
    verified_by: Optional[str] = None
    notes: Optional[str] = None

class SessionResponse(BaseModel):
    id: int
    session_code: str
    coupon_id: Optional[str] = None
    slot_id: int
    user_id: Optional[int] = None
    vehicle_id: Optional[int] = None
    booking_id: Optional[int] = None
    plate_number: str
    exit_plate_number: Optional[str] = None
    vehicle_type: str
    entry_time: datetime.datetime
    exit_time: Optional[datetime.datetime] = None
    duration_minutes: int
    hourly_rate: float
    total_amount: float
    status: str
    payment_status: str
    verification_status: str = "Verified"
    verification_stage: Optional[str] = None
    verification_area: Optional[str] = None
    in_side_verification: bool = False
    verification_reason: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[datetime.datetime] = None
    verification_notes: Optional[str] = None
    entry_guard_name: Optional[str] = None
    exit_guard_name: Optional[str] = None
    is_emergency: bool = False
    emergency_service_type: Optional[str] = None
    priority_level: str = "Normal"
    notes: Optional[str] = None
    slot_number: Optional[str] = None
    slot_floor: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- Payments -----------------
class PaymentCreate(BaseModel):
    session_id: Optional[int] = None
    booking_id: Optional[int] = None
    amount: float
    payment_method: str = "Credit Card"  # Cash, Credit Card, Debit Card, UPI, Wallet
    payment_type: str = "Parking"  # Parking, EV Charging, Helmet Rental
    notes: Optional[str] = None

class PaymentResponse(BaseModel):
    id: int
    transaction_id: str
    user_id: Optional[int] = None
    session_id: Optional[int] = None
    booking_id: Optional[int] = None
    amount: float
    payment_method: str
    payment_status: str
    payment_type: str
    paid_at: datetime.datetime
    notes: Optional[str] = None
    user_name: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- EV Charging -----------------
class EVStationCreate(BaseModel):
    station_code: str
    name: str
    connector_type: str = "Type 2"
    power_output_kw: float = 22.0
    floor: str = "Ground"
    hourly_rate: float = 25.0
    status: str = "Available"

class EVStationUpdate(BaseModel):
    name: Optional[str] = None
    connector_type: Optional[str] = None
    power_output_kw: Optional[float] = None
    floor: Optional[str] = None
    status: Optional[str] = None
    hourly_rate: Optional[float] = None
    is_active: Optional[bool] = None

class EVStationResponse(BaseModel):
    id: int
    station_code: str
    name: str
    connector_type: str
    power_output_kw: float
    floor: str
    status: str
    hourly_rate: float
    is_active: bool

    class Config:
        from_attributes = True

class EVReserveRequest(BaseModel):
    station_id: int
    plate_number: str
    vehicle_id: Optional[int] = None
    estimated_hours: float = 1.0

class EVSessionResponse(BaseModel):
    id: int
    session_code: str
    station_id: int
    station_name: Optional[str] = None
    user_id: int
    user_name: Optional[str] = None
    plate_number: str
    start_time: datetime.datetime
    end_time: Optional[datetime.datetime] = None
    duration_minutes: int
    energy_consumed_kwh: float
    total_amount: float
    status: str
    payment_status: str

    class Config:
        from_attributes = True

# ----------------- Helmets -----------------
class HelmetCreate(BaseModel):
    helmet_code: str
    size: str = "M"
    condition: str = "Good"
    status: str = "Available"
    rental_price: float = 15.0

class HelmetUpdate(BaseModel):
    size: Optional[str] = None
    condition: Optional[str] = None
    status: Optional[str] = None
    rental_price: Optional[float] = None

class HelmetResponse(BaseModel):
    id: int
    helmet_code: str
    size: str
    condition: str
    status: str
    rental_price: float

    class Config:
        from_attributes = True

class HelmetRentalRequest(BaseModel):
    helmet_id: int
    notes: Optional[str] = None

class HelmetRentalResponse(BaseModel):
    id: int
    rental_code: str
    helmet_id: int
    helmet_code: Optional[str] = None
    helmet_size: Optional[str] = None
    user_id: int
    user_name: Optional[str] = None
    request_time: datetime.datetime
    rental_start: Optional[datetime.datetime] = None
    rental_end: Optional[datetime.datetime] = None
    fee: float
    status: str
    payment_status: str
    notes: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- Emergency & Accident -----------------
class EmergencyCreate(BaseModel):
    reporter_name: str
    reporter_phone: str
    report_type: str
    location: str
    vehicle_plate: Optional[str] = None
    description: str

class EmergencyUpdate(BaseModel):
    status: str  # Reported, Investigating, Dispatched, Resolved
    response_notes: Optional[str] = None

class EmergencyResponse(BaseModel):
    id: int
    user_id: Optional[int] = None
    reporter_name: str
    reporter_phone: str
    report_type: str
    location: str
    vehicle_plate: Optional[str] = None
    description: str
    status: str
    response_notes: Optional[str] = None
    created_at: datetime.datetime
    resolved_at: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

# ----------------- CCTV & Security -----------------
class CameraCreate(BaseModel):
    camera_code: str
    location: str
    floor: str
    coverage_area: str
    status: str = "Active"
    ip_address: str = "192.168.1.100"

class CameraUpdate(BaseModel):
    location: Optional[str] = None
    floor: Optional[str] = None
    coverage_area: Optional[str] = None
    status: Optional[str] = None
    ip_address: Optional[str] = None

class CameraResponse(BaseModel):
    id: int
    camera_code: str
    location: str
    floor: str
    status: str
    coverage_area: str
    ip_address: str
    last_heartbeat: Optional[datetime.datetime] = None

    class Config:
        from_attributes = True

class SecurityLogCreate(BaseModel):
    camera_id: Optional[int] = None
    event_type: str
    details: str
    severity: str = "Info"

class SecurityLogResponse(BaseModel):
    id: int
    camera_id: Optional[int] = None
    camera_code: Optional[str] = None
    event_type: str
    details: str
    severity: str
    timestamp: datetime.datetime

    class Config:
        from_attributes = True

# ----------------- Staff & Duty -----------------
class StaffCreate(BaseModel):
    name: str
    badge_number: str
    role: str = "Security Guard"
    contact_number: str
    assigned_zone: str = "Ground Floor"
    status: str = "On Duty"

class StaffUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    contact_number: Optional[str] = None
    assigned_zone: Optional[str] = None
    status: Optional[str] = None

class StaffResponse(BaseModel):
    id: int
    name: str
    badge_number: str
    role: str
    contact_number: str
    assigned_zone: str
    status: str

    class Config:
        from_attributes = True

class DutyCheckInRequest(BaseModel):
    staff_id: int
    shift_name: str = "Morning (06:00 - 14:00)"
    notes: Optional[str] = None

class DutyCheckOutRequest(BaseModel):
    notes: Optional[str] = None

class StaffDutyLogResponse(BaseModel):
    id: int
    staff_id: int
    staff_name: Optional[str] = None
    duty_start: datetime.datetime
    duty_end: Optional[datetime.datetime] = None
    shift_name: str
    notes: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- System Settings -----------------
class SettingResponse(BaseModel):
    key: str
    value: str
    description: Optional[str] = None

class SettingsBatchUpdate(BaseModel):
    settings: dict

# ----------------- Dashboard Stats -----------------
class DashboardStats(BaseModel):
    total_slots: int
    available_slots: int
    occupied_slots: int
    reserved_slots: int
    maintenance_slots: int
    active_vehicles_count: int
    today_revenue: float
    total_revenue: float
    active_ev_sessions: int
    active_helmet_rentals: int
    open_emergencies: int
    guards_on_duty: int

# ----------------- Guard Traffic Management -----------------
class TrafficQueueCreate(BaseModel):
    lane: str  # Entry, Exit
    plate_number: str = Field(..., min_length=1, max_length=30)
    vehicle_type: str = "Car"
    coupon_id: Optional[str] = None
    notes: Optional[str] = None

class TrafficQueueActionRequest(BaseModel):
    action: str  # Clear, Divert to Side Area
    notes: Optional[str] = None

class TrafficLaneFlowRequest(BaseModel):
    flow_mode: Optional[str] = None  # Normal, Heavy Traffic Express
    unblock_lanes: bool = False
    notes: Optional[str] = None

class TrafficQueueResponse(BaseModel):
    id: int
    lane: str
    plate_number: str
    vehicle_type: str
    coupon_id: Optional[str] = None
    status: str
    handled_by: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime.datetime
    updated_at: datetime.datetime

    class Config:
        from_attributes = True

class GuardActivityResponse(BaseModel):
    id: int
    guard_user_id: Optional[int] = None
    guard_name: str
    action_type: str
    lane: str
    plate_number: Optional[str] = None
    coupon_id: Optional[str] = None
    slot_number: Optional[str] = None
    traffic_status: str
    details: str
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class TrafficStatusResponse(BaseModel):
    flow_mode: str
    congestion_level: str
    alerts: List[str]
    entry_lane_status: str
    exit_lane_status: str
    entry_queue_count: int
    exit_queue_count: int
    side_verification_count: int
    total_slots: int
    available_slots: int
    occupied_slots: int
    reserved_slots: int
    occupancy_percent: float
    entry_queue: List[TrafficQueueResponse]
    exit_queue: List[TrafficQueueResponse]

