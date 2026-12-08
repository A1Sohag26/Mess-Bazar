from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from config.settings import settings

raw_url = settings.DATABASE_URL
if raw_url.startswith("sqlite:///") and not raw_url.startswith("sqlite+aiosqlite:///"):
    raw_url = raw_url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)

is_sqlite = raw_url.startswith("sqlite")
connect_args = {"timeout": 30, "check_same_thread": False} if is_sqlite else {}

async_engine = create_async_engine(
    raw_url,
    echo=False,
    future=True,
    connect_args=connect_args,
)

if is_sqlite:
    @event.listens_for(async_engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def init_db():
    """সার্ভার চালু হওয়ার সময় ডেটাবেজের সব টেবিল স্বয়ংক্রিয়ভাবে তৈরি করে"""
    from database import models  # noqa: F401
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)