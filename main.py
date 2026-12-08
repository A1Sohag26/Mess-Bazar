import sqlite3
from datetime import datetime
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from api.routes_chat import router as chat_router
from api.routes_admin import router as admin_router
from api.routes_reviews import router as reviews_router
from workers.scheduler import start_scheduler, stop_scheduler
from database.connection import init_db


def init_profile_table():
    try:
        conn = sqlite3.connect("mess_bazar.db")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS customer_profiles (
                email TEXT PRIMARY KEY,
                google_name TEXT,
                avatar_url TEXT,
                mess_name TEXT,
                phone TEXT,
                zone TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()
        conn.close()
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    init_profile_table()
    start_scheduler()
    yield
    stop_scheduler()


app = FastAPI(
    title="Mess Bazar",
    version="1.0.0",
    lifespan=lifespan,
)


# পুরো ওয়েবসাইটে ইংরেজি এরর বা সংখ্যার বদলে সহজ বাংলা বার্তা দেখানোর ব্যবস্থা
@app.exception_handler(RequestValidationError)
async def friendly_validation_handler(request, exc):
    return JSONResponse(
        status_code=400,
        content={"detail": "অনুগ্রহ করে সব তথ্য সঠিকভাবে পূরণ করে আবার চেষ্টা করুন।"},
    )


@app.exception_handler(Exception)
async def friendly_server_error_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"detail": "অনুগ্রহ করে কিছুক্ষণ পর আবার চেষ্টা করুন।"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(admin_router)
app.include_router(reviews_router)


class CustomerProfilePayload(BaseModel):
    email: str
    google_name: str = ""
    avatar_url: str = ""
    mess_name: str
    phone: str
    zone: str


@app.post("/api/profile/save")
async def save_customer_profile(payload: CustomerProfilePayload):
    try:
        conn = sqlite3.connect("mess_bazar.db")
        conn.execute("""
            INSERT INTO customer_profiles (email, google_name, avatar_url, mess_name, phone, zone, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(email) DO UPDATE SET
                google_name=excluded.google_name,
                avatar_url=excluded.avatar_url,
                mess_name=excluded.mess_name,
                phone=excluded.phone,
                zone=excluded.zone,
                updated_at=excluded.updated_at
        """, (
            payload.email.strip(),
            payload.google_name.strip(),
            payload.avatar_url.strip(),
            payload.mess_name.strip(),
            payload.phone.strip(),
            payload.zone.strip(),
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ))
        conn.commit()
        conn.close()
    except Exception:
        pass
    return {"status": "saved"}


@app.get("/health")
async def health_check():
    return {"status": "online", "city": "Khulna", "service": "Mess Bazar Engine"}


app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")