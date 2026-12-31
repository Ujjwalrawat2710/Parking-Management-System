import os
from pathlib import Path

# Base directories
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "parking_system.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

# Security configuration
SECRET_KEY = os.environ.get("PARKING_SECRET_KEY", "smart-parking-secure-secret-key-2026")
TOKEN_EXPIRE_HOURS = 24
PASSWORD_SALT_ROUNDS = 100000

# Default parking rates (hourly)
DEFAULT_RATES = {
    "rate_car_hourly": 20.0,
    "rate_bike_hourly": 10.0,
    "rate_ev_hourly": 25.0,
    "rate_truck_hourly": 40.0,
    "rate_grace_period_mins": 15,
    "rate_helmet_flat": 15.0,
    "rate_ev_kwh": 8.0,
    "facility_name": "Metro Smart Parking Facility - Bengaluru",
    "emergency_helpline": "+91 1800 120 7275 / 112",
    "medical_first_aid_contact": "Booth B1 - First Aid Post (Call 108 / Ext. 402)",
    "emergency_national_erss": "112",
    "emergency_police_number": "100 / 112",
    "emergency_ambulance_number": "108 / 102",
    "emergency_fire_number": "101",
    "emergency_highway_helpline": "1033",
    "announcement": "Welcome to Metro Smart Parking. Level 1 & 2 EV chargers are fully operational. Speed limit inside facility: 15 km/h."
}

