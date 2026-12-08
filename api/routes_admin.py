import json
import os
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from config.security import verify_admin_token
from config.settings import settings
from database.connection import AsyncSessionLocal
from database.models import (
    MessProfile,
    Order,
    OrderItem,
    Product,
    VerifiedReview,
    mark_order_delivered,
    update_daily_price,
)
from services.route_service import get_zone_wise_orders
from services.sourcing_service import generate_farmer_sourcing_list

router = APIRouter(prefix="/api/admin", tags=["Admin Control"])

WEIGHT_UNITS = {"কেজি", "kg", "গ্রাম", "gm", "g"}
COMPLAINTS_LOG_FILE = "complaints_log.json"


class PriceUpdateItem(BaseModel):
    item_name: str = Field(..., example="আলু")
    unit: str = Field(default="কেজি", example="কেজি")
    farmer_buy_price: float = Field(default=0.0, ge=0, example=24.0)
    mess_sell_price: float = Field(default=0.0, ge=0, example=30.0)
    in_stock: bool = True

    @model_validator(mode="after")
    def validate_prices(self):
        if self.in_stock:
            if self.farmer_buy_price <= 0 or self.mess_sell_price <= 0:
                raise ValueError(f"'{self.item_name}' স্টকে থাকলে কেনা ও বিক্রয়মূল্য শূন্যের বেশি হতে হবে।")
            if self.mess_sell_price < self.farmer_buy_price:
                raise ValueError(f"'{self.item_name}'-এর বিক্রয়মূল্য কেনা দামের চেয়ে কম হতে পারবে না।")
        return self


class ConfirmPendingPriceRequest(BaseModel):
    total_bill_bdt: float = Field(..., gt=0, example=450.0)
    notes: str = Field(default="", example="ফোনে কথা বলে দাম চূড়ান্ত করা হয়েছে")


def check_admin(x_admin_token: str = Header(...)):
    if not verify_admin_token(x_admin_token):
        raise HTTPException(status_code=401, detail="অবৈধ অ্যাডমিন টোকেন!")
    return True


def _find_order_stmt(order_ref: str):
    clean_ref = order_ref.strip()
    if clean_ref.isdigit():
        return select(Order).where(Order.id == int(clean_ref))
    if hasattr(Order, "order_code"):
        return select(Order).where(Order.order_code == clean_ref)
    if clean_ref.upper().startswith("ORD-") and clean_ref[4:].isdigit():
        return select(Order).where(Order.id == int(clean_ref[4:]))
    return select(Order).where(Order.id == -1)


def _format_order_code(order: Order) -> str:
    code = getattr(order, "order_code", None)
    return code if code else f"ORD-{order.id:04d}"


def _format_items_summary(order: Order) -> str:
    items = getattr(order, "items", []) or []
    parts = [
        f"{it.product.name_bn} {it.quantity:g} {it.product.unit}"
        for it in items
        if getattr(it, "product", None) is not None
    ]
    return ", ".join(parts) if parts else "মেস বাজার"


def _read_complaints_log() -> list[dict]:
    if not os.path.exists(COMPLAINTS_LOG_FILE):
        return []
    try:
        with open(COMPLAINTS_LOG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _write_complaints_log(records: list[dict]) -> None:
    with open(COMPLAINTS_LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)


@router.post("/prices/update", dependencies=[Depends(check_admin)])
async def set_today_prices(items: list[PriceUpdateItem]):
    """এক ক্লিকে আজকের সবজির দাম ও স্টক আপডেট"""
    updated = await update_daily_price([item.model_dump() for item in items])
    return {"status": "success", "updated_count": updated}


@router.delete("/prices/{item_name}", dependencies=[Depends(check_admin)])
async def delete_price_item(item_name: str):
    """ভুল বানানে যোগ হওয়া বা অপ্রয়োজনীয় পণ্য তালিকা থেকে মুছে ফেলা"""
    clean_name = item_name.strip()
    async with AsyncSessionLocal() as session:
        try:
            result = await session.execute(delete(Product).where(Product.name_bn == clean_name))
            await session.commit()
            if result.rowcount == 0:
                raise HTTPException(status_code=404, detail="পণ্যটি খুঁজে পাওয়া যায়নি")
            return {"status": "deleted", "item_name": clean_name}
        except IntegrityError:
            await session.rollback()
            prod = (await session.execute(select(Product).where(Product.name_bn == clean_name))).scalar_one_or_none()
            if prod:
                prod.is_available = False
                await session.commit()
            return {"status": "marked_out_of_stock", "item_name": clean_name}


@router.get("/sourcing-list", dependencies=[Depends(check_admin)])
async def get_morning_sourcing_list():
    """ভোরের বাজার লিস্ট (শুধুমাত্র ওজনভিত্তিক সবজিতে ৪% ঘাটতি বাফারসহ)"""
    raw_totals = await generate_farmer_sourcing_list()
    buffer_multiplier = 1 + (settings.SHRINKAGE_BUFFER_PERCENT / 100)

    adjusted_list = []
    for item, data in raw_totals.items():
        if isinstance(data, dict):
            qty = float(data.get("qty", 0))
            unit = str(data.get("unit", "কেজি"))
        else:
            qty = float(data)
            unit = "কেজি"

        apply_buffer = unit.strip().lower() in WEIGHT_UNITS
        buy_qty = round(qty * buffer_multiplier, 2) if apply_buffer else round(qty, 2)

        adjusted_list.append({
            "item": item,
            "unit": unit,
            "mess_ordered_qty": round(qty, 2),
            "buy_with_buffer": buy_qty,
            "buffer_applied": f"{settings.SHRINKAGE_BUFFER_PERCENT}%" if apply_buffer else "0%",
        })

    return {
        "default_shrinkage_percent": settings.SHRINKAGE_BUFFER_PERCENT,
        "sourcing_summary": adjusted_list,
    }


@router.get("/orders", dependencies=[Depends(check_admin)])
async def get_all_orders_for_admin():
    """Price Pending ও Confirmed সব অর্ডারের তালিকা দেখা"""
    async with AsyncSessionLocal() as session:
        stmt = (
            select(Order, MessProfile.mess_name, MessProfile.zone, MessProfile.full_address, MessProfile.phone)
            .join(MessProfile, Order.mess_id == MessProfile.id)
            .options(selectinload(Order.items).selectinload(OrderItem.product))
            .order_by(Order.id.desc())
        )
        rows = (await session.execute(stmt)).all()
        return {
            "orders": [
                {
                    "id": order.id,
                    "order_code": _format_order_code(order),
                    "mess_name": mess_name,
                    "zone": zone,
                    "address": full_address,
                    "phone": phone,
                    "items_summary": _format_items_summary(order),
                    "total_bill_bdt": order.total_amount,
                    "status": order.order_status,
                    "review_pin": order.delivery_pin or "",
                }
                for order, mess_name, zone, full_address, phone in rows
            ]
        }


@router.post("/orders/{order_ref}/confirm-price", dependencies=[Depends(check_admin)])
async def confirm_pending_order_price(order_ref: str, payload: ConfirmPendingPriceRequest):
    """ফোনে কথা বলার পর Price Pending অর্ডারে চূড়ান্ত দাম বসিয়ে Confirmed করা"""
    async with AsyncSessionLocal() as session:
        order = (await session.execute(_find_order_stmt(order_ref))).scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="অর্ডার খুঁজে পাওয়া যায়নি")

        final_bill = round(payload.total_bill_bdt, 2)
        order.total_amount = final_bill
        order.order_status = "Confirmed"
        await session.commit()
        return {
            "status": "Confirmed",
            "order_code": _format_order_code(order),
            "total_bill_bdt": final_bill,
        }


@router.post("/orders/{order_ref}/cancel", dependencies=[Depends(check_admin)])
async def cancel_order_by_admin(order_ref: str):
    """ভুয়া অর্ডার বা কাস্টমারের অনুরোধে অর্ডার বাতিল করা"""
    async with AsyncSessionLocal() as session:
        order = (await session.execute(_find_order_stmt(order_ref))).scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="অর্ডার খুঁজে পাওয়া যায়নি")

        order.order_status = "Cancelled"
        await session.commit()
        return {"status": "Cancelled", "order_code": _format_order_code(order)}


@router.get("/delivery-routes", dependencies=[Depends(check_admin)])
async def get_grouped_delivery_routes():
    """খুলনার এলাকাভিত্তিক ডেলিভারি তালিকা"""
    routes = await get_zone_wise_orders()
    return {"zones": routes}


@router.post("/orders/{order_ref}/deliver", dependencies=[Depends(check_admin)])
async def confirm_order_delivery(order_ref: str):
    """ডেলিভারি সম্পন্ন হলে অর্ডার Delivered করবে এবং রিভিউ পিন আনলক করবে"""
    async with AsyncSessionLocal() as session:
        order = (await session.execute(_find_order_stmt(order_ref))).scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="অর্ডার খুঁজে পাওয়া যায়নি")
        target_id = order.id

    ok = await mark_order_delivered(target_id)
    if not ok:
        raise HTTPException(status_code=404, detail="অর্ডার খুঁজে পাওয়া যায়নি")
    return {"status": "delivered", "order_ref": order_ref}


@router.get("/reviews", dependencies=[Depends(check_admin)])
async def get_all_reviews_for_admin():
    """অ্যাডমিন প্যানেলের জন্য মেস বা স্টুডেন্টের নাম, মোবাইল নম্বর ও অর্ডার কোডসহ সব রিভিউ"""
    async with AsyncSessionLocal() as session:
        stmt = (
            select(VerifiedReview, Order, MessProfile.phone)
            .join(Order, VerifiedReview.order_id == Order.id)
            .join(MessProfile, Order.mess_id == MessProfile.id)
            .order_by(VerifiedReview.id.desc())
        )
        rows = (await session.execute(stmt)).all()
        return {
            "reviews": [
                {
                    "id": rev.id,
                    "order_code": _format_order_code(order),
                    "mess_name": rev.mess_name,
                    "zone": rev.zone,
                    "phone": phone,
                    "items_bought": rev.items_bought,
                    "comment": rev.comment,
                    "image_url": rev.image_url,
                    "is_visible": rev.is_visible,
                }
                for rev, order, phone in rows
            ]
        }


@router.post("/reviews/{review_id}/toggle", dependencies=[Depends(check_admin)])
async def toggle_review_visibility(review_id: int):
    """১ ক্লিকে কোনো রিভিউ পাবলিক ওয়াল থেকে লুকানো বা দৃশ্যমান করা"""
    async with AsyncSessionLocal() as session:
        rev = (await session.execute(select(VerifiedReview).where(VerifiedReview.id == review_id))).scalar_one_or_none()
        if not rev:
            raise HTTPException(status_code=404, detail="রিভিউ পাওয়া যায়নি")
        rev.is_visible = not rev.is_visible
        await session.commit()
        return {"id": rev.id, "is_visible": rev.is_visible}


@router.get("/complaints", dependencies=[Depends(check_admin)])
async def get_all_complaints_for_admin():
    """সংরক্ষিত সব কাস্টমার অভিযোগ নতুন থেকে পুরনো ক্রমে দেখায়"""
    records = _read_complaints_log()
    indexed = []
    for idx in range(len(records) - 1, -1, -1):
        item = records[idx]
        indexed.append({
            "index": idx,
            "timestamp": item.get("timestamp", ""),
            "mess_name": item.get("mess_name", ""),
            "area": item.get("area", ""),
            "phone": item.get("phone", ""),
            "order_pin": item.get("order_pin", ""),
            "complaint_text": item.get("complaint_text", ""),
        })
    return {"complaints": indexed}


@router.delete("/complaints/{index}", dependencies=[Depends(check_admin)])
async def delete_complaint_by_index(index: int):
    """সমাধান হওয়া বা অপ্রয়োজনীয় অভিযোগ তালিকা থেকে মুছে ফেলে"""
    records = _read_complaints_log()
    if index < 0 or index >= len(records):
        raise HTTPException(status_code=404, detail="অভিযোগটি খুঁজে পাওয়া যায়নি")
    records.pop(index)
    _write_complaints_log(records)
    return {"status": "deleted", "index": index}