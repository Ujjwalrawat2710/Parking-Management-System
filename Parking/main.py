import os
from contextlib import asynccontextmanager
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app.database import engine, Base
from app.seed import seed_database

# Routers
from app.routes.auth import router as auth_router
from app.routes.users import router as users_router
from app.routes.vehicles import router as vehicles_router
from app.routes.slots import router as slots_router
from app.routes.bookings import router as bookings_router
from app.routes.sessions import router as sessions_router
from app.routes.payments import router as payments_router
from app.routes.ev_charging import router as ev_charging_router
from app.routes.helmets import router as helmets_router
from app.routes.emergency import router as emergency_router
from app.routes.security import router as security_router
from app.routes.staff import router as staff_router
from app.routes.settings import router as settings_router
from app.routes.reports import router as reports_router
from app.routes.traffic import router as traffic_router

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "app" / "static"
TEMPLATES_DIR = BASE_DIR / "app" / "templates"

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure database tables exist and seed initial data
    Base.metadata.create_all(bind=engine)
    seed_database()
    yield

app = FastAPI(
    title="Smart Parking Management System",
    description="Full-featured modern parking management, advance booking, EV charging, and safety facility platform.",
    version="1.0.0",
    lifespan=lifespan
)

# CORS setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Mount API Routers
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(vehicles_router)
app.include_router(slots_router)
app.include_router(bookings_router)
app.include_router(sessions_router)
app.include_router(payments_router)
app.include_router(ev_charging_router)
app.include_router(helmets_router)
app.include_router(emergency_router)
app.include_router(security_router)
app.include_router(staff_router)
app.include_router(settings_router)
app.include_router(reports_router)
app.include_router(traffic_router)

# HTML Page Endpoints
@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(TEMPLATES_DIR / "index.html")

@app.get("/login", include_in_schema=False)
def serve_login():
    return FileResponse(TEMPLATES_DIR / "login.html")

@app.get("/register", include_in_schema=False)
def serve_register():
    return FileResponse(TEMPLATES_DIR / "register.html")

@app.get("/admin-login", include_in_schema=False)
def serve_admin_login():
    return FileResponse(TEMPLATES_DIR / "admin_login.html")

@app.get("/admin-setup", include_in_schema=False)
def serve_admin_setup():
    return FileResponse(TEMPLATES_DIR / "admin_setup.html")

@app.get("/user-dashboard", include_in_schema=False)
def serve_user_dashboard():
    return FileResponse(TEMPLATES_DIR / "user_dashboard.html")

@app.get("/admin-dashboard", include_in_schema=False)
def serve_admin_dashboard():
    return FileResponse(TEMPLATES_DIR / "admin_dashboard.html")

@app.get("/guard-login", include_in_schema=False)
def serve_guard_login():
    return FileResponse(TEMPLATES_DIR / "guard_login.html")

@app.get("/guard-dashboard", include_in_schema=False)
def serve_guard_dashboard():
    return FileResponse(TEMPLATES_DIR / "guard_dashboard.html")

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

