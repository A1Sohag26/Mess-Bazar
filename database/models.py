import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
    select,
)
from sqlalchemy.orm import Session, relationship, selectinload

from config.settings import settings
from database.connection import AsyncSessionLocal, Base

DAILY_MAX_ORDERS_PER_PHONE = 10


class MessProfile(Base):
    """খুলনার মেস ও হোস্টেলগুলোর স্থায়ী প্রোফাইল"""
    __tablename__ = "mess_profiles"

    id = Column(Integer, primary_key=True, index=True)
    mess_name = Column(String(120), nullable=False)
    zone = Column(String(60), index=True, nullable=False)
    full_address = Column(Text, nullable=False)
    manager_name = Column(String(100), nullable=False)
    phone = Column(String(20), unique=True, index=True, nullable=False)
    backup_phone = Column(String(20), nullable=True)
    member_count = Column(Integer, default=10)
    is_verified = Column(Boolean, default=False)
    due_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    orders = relationship("Order", back_populates="mess")


class Farmer(Base):
    """সরাসরি কৃষক বা গ্রাম পর্যায়ের সরবরাহকারীদের তথ্য"""
    __tablename__ = "farmers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    village = Column(String(100), nullable=False)
    phone = Column(String(20), unique=True, nullable=False)
    specialty = Column(String(150), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Product(Base):
    """প্রতিদিনের সবজি, ডিম ও মুদি পণ্যের তালিকা এবং বাজারদর"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name_bn = Column(String(100), nullable=False)
    keywords = Column(String(200), nullable=False)
    unit = Column(String(20), default="কেজি")
    farmer_buy_price = Column(Float, nullable=False)
    mess_sell_price = Column(Float, nullable=False)
    market_retail_price = Column(Float, nullable=True)
    is_available = Column(Boolean, default=True)
    is_perishable = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    order_items = relationship("OrderItem", back_populates="product")


class Order(Base):
    """মেস থেকে আসা প্রতিটি অর্ডারের মূল রেকর্ড"""
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(30), unique=True, index=True, nullable=False)
    mess_id = Column(Integer, ForeignKey("mess_profiles.id"), nullable=False)
    delivery_date = Column(String(20), index=True, nullable=False)
    delivery_slot = Column(String(80), default="Morning Delivery")
    total_amount = Column(Float, default=0.0)
    delivery_charge = Column(Float, default=0.0)
    payment_method = Column(String(30), default="COD")
    payment_status = Column(String(30), default="Unpaid")
    bkash_trx_id = Column(String(50), nullable=True)
    order_status = Column(String(30), default="Pending")
    delivery_pin = Column(String(10), unique=True, index=True, nullable=True)
    is_reviewed = Column(Boolean, default=False)
    delivered_at = Column(DateTime, nullable=True)
    special_note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    mess = relationship("MessProfile", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    """একটি অর্ডারের ভেতরে থাকা প্রতিটি সবজি/পণ্যের আলাদা হিসাব"""
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Float, nullable=False)
    unit_price = Column(Float, nullable=False)
    subtotal = Column(Float, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")


class DailySourcingLog(Base):
    """ভোরের বাজার সংগ্রহ, যাতায়াত খরচ, ওজন ঘাটতি (Shrinkage) ও নিট লাভের খাতা"""
    __tablename__ = "daily_sourcing_logs"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(String(20), unique=True, index=True, nullable=False)
    total_ordered_kg = Column(Float, default=0.0)
    total_bought_kg = Column(Float, default=0.0)
    farmer_purchase_cost = Column(Float, default=0.0)
    transport_cost = Column(Float, default=0.0)
    packaging_cost = Column(Float, default=0.0)
    shrinkage_loss = Column(Float, default=0.0)
    total_revenue = Column(Float, default=0.0)
    net_profit = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)


class VerifiedReview(Base):
    """ডেলিভারি পিন যাচাইকৃত ফটো রিভিউ"""
    __tablename__ = "verified_reviews"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, unique=True, index=True, nullable=False)
    mess_name = Column(String(120), nullable=False)
    zone = Column(String(60), nullable=False)
    items_bought = Column(Text, nullable=False)
    comment = Column(String(300), nullable=False)
    image_url = Column(String(255), nullable=False)
    is_visible = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


_sync_url = settings.DATABASE_URL.replace("+aiosqlite", "").replace("+asyncpg", "")
_sync_connect_args = {"timeout": 30, "check_same_thread": False} if _sync_url.startswith("sqlite") else {}
_sync_engine = create_engine(_sync_url, future=True, connect_args=_sync_connect_args)


def fetch_live_prices_from_db() -> dict:
    try:
        with Session(_sync_engine) as session:
            products = (
                session.execute(
                    select(Product).where(Product.is_available.is_(True), Product.mess_sell_price > 0)
                )
                .scalars()
                .all()
            )
            return {
                p.name_bn: {
                    "price": p.mess_sell_price,
                    "unit": p.unit,
                    "aliases": [a.strip() for a in p.keywords.split(",") if a.strip()],
                }
                for p in products
            }
    except Exception:
        return {}


def _generate_unique_pin(session: Session) -> str:
    """ডেটাবেজে আগে থেকে নেই এমন ইউনিক ৬ সংখ্যার পিন তৈরি করে"""
    while True:
        pin = str(secrets.randbelow(900000) + 100000)
        exists = session.execute(select(Order.id).where(Order.delivery_pin == pin)).first()
        if not exists:
            return pin


def save_order_to_db(order_record: dict) -> str:
    """অর্ডার সেভ করে ইউনিক ৬ সংখ্যার রিভিউ পিন রিটার্ন করে (প্রতিদিন একই নম্বরে সর্বোচ্চ ১০টি অর্ডার)"""
    bd_now = settings.get_bd_time()
    # রাত ১২:০০টার আগে হোক বা পরে—যে ক্যালেন্ডার তারিখে অর্ডার হবে, তার পরের দিনের সকালে ডেলিভারি হবে
    delivery_dt = bd_now + timedelta(days=1)
    scheduled_delivery_date = delivery_dt.strftime("%Y-%m-%d")

    # আজকের বাংলাদেশ দিনের শুরু ও শেষ সময় UTC-তে রূপান্তর (Order.created_at UTC-তে সেভ হয়)
    bd_tz = ZoneInfo(settings.TIMEZONE)
    bd_day_start = bd_now.replace(hour=0, minute=0, second=0, microsecond=0)
    if bd_day_start.tzinfo is None:
        bd_day_start = bd_day_start.replace(tzinfo=bd_tz)
    utc_day_start = bd_day_start.astimezone(timezone.utc).replace(tzinfo=None)
    utc_day_end = utc_day_start + timedelta(days=1)

    with Session(_sync_engine) as session:
        mess = session.execute(
            select(MessProfile).where(MessProfile.phone == order_record["phone"])
        ).scalar_one_or_none()

        # একই মোবাইল নম্বর থেকে আজকে ইতিমধ্যে কয়টি অর্ডার হয়েছে তা যাচাই
        if mess:
            today_order_count = session.execute(
                select(func.count(Order.id)).where(
                    Order.mess_id == mess.id,
                    Order.created_at >= utc_day_start,
                    Order.created_at < utc_day_end,
                )
            ).scalar_one()

            if today_order_count >= DAILY_MAX_ORDERS_PER_PHONE:
                raise ValueError(
                    f"নিরাপত্তা ও স্প্যাম প্রতিরোধের স্বার্থে একই মোবাইল নম্বর থেকে একদিনে সর্বোচ্চ {DAILY_MAX_ORDERS_PER_PHONE}টির বেশি অর্ডার বা পিন তৈরি করা যায় না। অনুগ্রহ করে আগামীকাল আবার চেষ্টা করুন।"
                )

        pin = _generate_unique_pin(session)
        address_text = order_record.get("address") or order_record["area"]
        if not mess:
            mess = MessProfile(
                mess_name=order_record["mess_name"],
                zone=order_record["area"],
                full_address=address_text,
                manager_name=order_record["mess_name"],
                phone=order_record["phone"],
            )
            session.add(mess)
            session.flush()
        else:
            mess.mess_name = order_record["mess_name"] or mess.mess_name
            mess.zone = order_record["area"] or mess.zone
            if order_record.get("address"):
                mess.full_address = order_record["address"]

        order = Order(
            order_code=order_record["order_id"],
            mess_id=mess.id,
            delivery_date=scheduled_delivery_date,
            total_amount=order_record["total_bill_bdt"],
            order_status=order_record.get("status", "Confirmed"),
            delivery_pin=pin,
            is_reviewed=False,
            special_note=order_record.get("notes", ""),
        )
        session.add(order)
        session.flush()

        for item in order_record["items"]:
            prod = session.execute(
                select(Product).where(Product.name_bn == item["item"])
            ).scalar_one_or_none()
            if not prod:
                has_price = float(item.get("unit_price", 0) or 0) > 0
                raw_unit = item.get("unit", "কেজি")
                clean_unit = "কেজি" if raw_unit == "নির্ধারিতব্য" else raw_unit
                prod = Product(
                    name_bn=item["item"],
                    keywords=item["item"].lower(),
                    unit=clean_unit,
                    farmer_buy_price=round(item["unit_price"] * 0.85, 2) if has_price else 0.0,
                    mess_sell_price=item["unit_price"] if has_price else 0.0,
                    is_available=has_price,
                )
                session.add(prod)
                session.flush()

            session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=prod.id,
                    quantity=item["quantity"],
                    unit_price=item["unit_price"],
                    subtotal=item["subtotal"],
                )
            )
        session.commit()
    return pin


async def update_daily_price(items: list[dict]) -> int:
    count = 0
    async with AsyncSessionLocal() as session:
        for it in items:
            raw_name = it.get("item_name") or it.get("name_bn") or ""
            name = raw_name.strip()
            if not name:
                continue

            in_stock = it.get("in_stock", it.get("is_available", True))
            existing = (await session.execute(select(Product).where(Product.name_bn == name))).scalar_one_or_none()
            if existing:
                existing.unit = it.get("unit", existing.unit or "কেজি")
                existing.farmer_buy_price = it["farmer_buy_price"]
                existing.mess_sell_price = it["mess_sell_price"]
                existing.is_available = in_stock
            else:
                session.add(
                    Product(
                        name_bn=name,
                        keywords=name.lower(),
                        unit=it.get("unit", "কেজি"),
                        farmer_buy_price=it["farmer_buy_price"],
                        mess_sell_price=it["mess_sell_price"],
                        is_available=in_stock,
                    )
                )
            count += 1
        await session.commit()
    return count


async def mark_order_delivered(order_id: int) -> bool:
    async with AsyncSessionLocal() as session:
        order = (await session.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
        if not order:
            return False
        order.order_status = "Delivered"
        order.payment_status = "Paid"
        order.delivered_at = datetime.utcnow()
        await session.commit()
        return True


async def verify_review_pin(pin: str) -> Order | None:
    cutoff = datetime.utcnow() - timedelta(hours=48)
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Order)
            .options(selectinload(Order.mess), selectinload(Order.items).selectinload(OrderItem.product))
            .where(
                Order.delivery_pin == pin,
                Order.order_status == "Delivered",
                Order.is_reviewed.is_(False),
                Order.delivered_at >= cutoff,
            )
        )
        return result.scalar_one_or_none()