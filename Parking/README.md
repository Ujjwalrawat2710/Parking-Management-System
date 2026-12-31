# Smart Parking Management System

A complete, beginner-friendly, and production-ready **Smart Parking Management System** built with **Python**, **FastAPI**, **SQLAlchemy**, **SQLite**, and **HTML5 / CSS3 / Vanilla JavaScript**.

The system provides separate, secure portals for **Drivers (Users)** and **Facility Staff (Administrators)**, complete with real-time parking slot discovery, advance bookings, vehicle check-in/out, automated parking tariff calculation, Level 2/3 EV fast charging management, safety helmet rentals, on-site emergency assistance dispatch, CCTV coverage monitoring, and security guard duty shift tracking.

---

## 🌟 Key Features

### 1. User & Admin Authentication
- **Welcome Landing Page**: Separate options for User Login, Administrator Login, and New User Registration.
- **Role-Based Access Control**: Automatic `USER` role assignment for registrations; non-admin users cannot access admin endpoints.
- **Secure Password Hashing**: PBKDF2-HMAC-SHA256 with 100,000 iterations and cryptographic salting.
- **Initial Setup Protection**: Dedicated first-time admin setup page (`/admin-setup`) that automatically locks permanently once an administrator exists.

### 2. User Dashboard
- **Parking Slot Explorer**: Visual floor-by-floor view of slots with live filtering by Floor, Vehicle Type (Car, Bike, EV, Truck), and Availability.
- **My Vehicles**: Register and manage personal vehicles with license plates, vehicle types, and model details.
- **Advance Slot Reservation**: Reserve parking slots for future date & time with live fee estimation and conflict detection.
- **My Reservations**: View active bookings and cancel reservations with automated slot release.
- **Parking History & Billing**: View vehicle entry time, exit time, duration, fee calculation, and pay unsettled fees using simulated payment methods (Card, Cash, UPI, Wallet) with instant receipt generation.
- **EV Fast Charging Bay**: View Level 2/3 charging bays, start charging sessions, track energy consumed (kWh), and complete payments.
- **Helmet Rental Desk**: Check inventory of sanitized safety helmets (Sizes S, M, L, XL), request rentals, and record returns.
- **Safety & Emergency Desk**: Access facility helpline, request immediate assistance (Medical, Collision, Breakdown, Fire, Security), and receive live updates from dispatched staff.
- **Account Profile**: View account status, registration date, and securely log out.

### 3. Administrator Dashboard
- **Operations Overview**: 11 real-time KPI metrics (Total Slots, Available, Occupied, Reserved, Parked Vehicles, Today's Revenue, Total Revenue, Active EV Sessions, Active Helmet Rentals, Open Emergencies, Guards on Duty).
- **Entry & Exit Gate Control**: Check in arriving vehicles with automatic timestamps; check out vehicles with automated duration & tariff billing.
- **Slot Management**: Add new slots, edit slot details (floor, vehicle type, hourly tariff), toggle maintenance, or delete slots.
- **Advance Booking Control**: View all customer reservations, filter by status, approve, complete, or cancel bookings.
- **User Account Management**: Search registered users, view roles, and activate or deactivate accounts.
- **Complete History & Payments**: Searchable log of past parking sessions and financial transactions ledger.
- **EV Stations Management**: Add new charging stations, configure power ratings (kW) and connector types (CCS2, Type 2), and monitor charging sessions.
- **Helmet Inventory Control**: Add helmet units, track rentals, and process returns.
- **CCTV & Security Surveillance**: Monitor camera operational statuses across all floors, record security incidents, and maintain security logs.
- **Guard & Staff Duty Tracking**: Add guards and attendants, check in/out daily duty shifts, track shift timestamps, and monitor patrol zones.
- **Emergency Response Center**: Live incoming emergency requests, dispatch security/first-aid officers, update status (`Investigating`, `Dispatched`, `Resolved`), and append official response notes.
- **Pricing & Facility Configuration**: Live configurable tariffs for Cars, Bikes, EVs, Trucks, grace periods, facility name, emergency phone numbers, and public announcements.
- **Occupancy & Revenue Reports**: Floor-wise occupancy breakdown, revenue by service category, and payment methods summary.

---

## 🛠️ Technology Stack

- **Backend**: Python 3.10+ / Python 3.14 compatible, FastAPI, Starlette
- **ORM & Database**: SQLAlchemy 2.0+, SQLite 3
- **Frontend**: Clean HTML5, Modern Responsive CSS3 (CSS Variables, Flexbox/Grid), Vanilla JavaScript (ES6+ `fetch` API)
- **Security**: PBKDF2-HMAC-SHA256 password hashing, token-based session auth, Role-Based Access Control (RBAC)

---

## 📂 Project Architecture

```
Parking/
├── app/
│   ├── __init__.py
│   ├── config.py              # Configuration defaults, paths, rates
│   ├── database.py            # SQLite engine, sessionmaker, Base
│   ├── models.py              # 12 SQLAlchemy ORM models & relationships
│   ├── schemas.py             # Pydantic request/response schemas
│   ├── auth.py                # Password hashing, tokens, RBAC dependencies
│   ├── seed.py                # Database seeder (slots, EV, helmets, staff)
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py            # Login, register, admin setup, logout
│   │   ├── users.py           # User management (activate/deactivate)
│   │   ├── vehicles.py        # Vehicle CRUD (user-scoped)
│   │   ├── slots.py           # Parking slot management & filtering
│   │   ├── bookings.py        # Advance reservations & overlap checking
│   │   ├── sessions.py        # Gate entry & exit, duration & fee billing
│   │   ├── payments.py        # Payment transactions & receipts
│   │   ├── ev_charging.py     # EV stations & charging sessions
│   │   ├── helmets.py         # Helmet inventory & rental desk
│   │   ├── emergency.py       # Emergency assistance & incident reports
│   │   ├── security.py        # CCTV camera monitoring & security logs
│   │   ├── staff.py           # Staff directory & duty shift tracking
│   │   ├── settings.py        # System rates & facility configuration
│   │   └── reports.py         # Dashboard analytics & occupancy stats
│   ├── static/
│   │   ├── css/
│   │   │   └── styles.css     # Clean modern responsive UI stylesheet
│   │   └── js/
│   │       ├── api.js         # Fetch client, auth state, toast notifications
│   │       ├── auth.js        # Auth forms handler
│   │       ├── user_dashboard.js  # User dashboard interactivity
│   │       └── admin_dashboard.js # Admin console interactivity
│   └── templates/
│       ├── index.html         # Landing / Welcome page
│       ├── login.html         # User sign-in
│       ├── register.html      # New user registration
│       ├── admin_login.html   # Administrator sign-in
│       ├── admin_setup.html   # First-time admin setup
│       ├── user_dashboard.html # Complete User portal
│       └── admin_dashboard.html# Full-control Admin console
├── main.py                    # FastAPI application entrypoint
├── requirements.txt           # Python dependencies
├── test_system.py             # Complete automated test suite
└── README.md                  # Project documentation
```

---

## 🚀 Getting Started

### 1. Prerequisites
- Python 3.10, 3.11, 3.12, 3.13, or 3.14 installed on your machine.

### 2. Install Dependencies
Open a terminal in the project directory and install the requirements:
```bash
pip install -r requirements.txt
```

### 3. Initialize / Seed the Database
Run the seed script to create the SQLite database and populate default sample data:
```bash
python -m app.seed
```
*Note: The database is also automatically verified and initialized when the server starts!*

### 4. Run the Application
Start the FastAPI server using Uvicorn:
```bash
python main.py
```
Or directly with Uvicorn:
```bash
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Open your browser and navigate to:
**http://127.0.0.1:8000**

---

## 🔐 Default Credentials & Admin Setup

### Pre-Configured Accounts
| Role | Portal URL | Username | Password | Details |
|---|---|---|---|---|
| **Administrator** | `http://127.0.0.1:8000/admin-login` | `admin` | `Admin@12345` | Facility Administrator (+91 98450 12345) |
| **Demo User** | `http://127.0.0.1:8000/login` | `johndoe` | `User@12345` | Rajesh Sharma (+91 98765 43210, KA 01 AB 1234) |

### Creating a New Administrator
1. If starting with a fresh database or after clearing `parking_system.db`, navigate to:  
   `http://127.0.0.1:8000/admin-setup`
2. Fill out the Administrator username, name, email, and password.
3. Once submitted, the setup endpoint is permanently locked to prevent unauthorized admin creation.

---

## 🧪 Running the Test Suite

Execute the comprehensive automated test suite:
```bash
python test_system.py
```
This tests all 13 core modules:
1. Database initialization and default data seed
2. User registration and USER role enforcement
3. Password hashing with cryptographic salts
4. Role-based authorization & blocking non-admin access (403 Forbidden)
5. Vehicle registration and private user vehicle ownership
6. Slot creation, floor filtering, and status updates
7. Advance slot booking & double-booking overlap prevention
8. Vehicle gate check-in & slot status sync
9. Vehicle gate check-out, duration calculation, and fee billing
10. EV charging reservation, energy consumption (kWh) tracking, and payment
11. Helmet rental checkout, return, and fee charging
12. Emergency reporting, critical security event logging, guard dispatch, and resolution
13. Guard duty shift check-in and check-out logs
14. Configurable system tariffs and occupancy reports

---

## 📄 License
MIT License. Open-source for educational and commercial facility management.

