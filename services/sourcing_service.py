import math
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from config.settings import settings
from database.connection import AsyncSessionLocal
from database.models import DailySourcingLog, Order, OrderItem as DBOrderItem

WEIGHT_UNITS = {"kg", "কেজি", "gm", "gram", "গ্রাম"}


@dataclass
class OrderItem:
    item_id: str
    name_bn: str
    unit: str
    quantity: float
    selling_price_per_unit: float
    farmer_cost_per_unit: float
    is_fragile_or_counted: bool = False


@dataclass
class MessOrder:
    order_id: str
    mess_name: str
    zone: str
    address: str
    phone: str
    items: List[OrderItem]
    status: str = "CONFIRMED"


class SourcingService:
    """
    রাত ১২টার কাট-অফের পর সব মেসের অর্ডার একত্রিত করে পাইকারি বাজার থেকে
    মোট ক্রয়ের তালিকা (Sourcing List) এবং পণ্যের প্রকৃত মার্জিন হিসাব তৈরি করে।
    """

    def __init__(
        self,
        shrinkage_buffer_rate: float | None = None,
        breakage_buffer_rate: float = 0.02,
        actual_transport_cost: float = 0.0,
        actual_packaging_cost: float = 0.0,
    ):
        default_shrinkage = settings.SHRINKAGE_BUFFER_PERCENT / 100.0
        self.shrinkage_buffer_rate = (
            default_shrinkage if shrinkage_buffer_rate is None else shrinkage_buffer_rate
        )
        self.breakage_buffer_rate = breakage_buffer_rate
        self.actual_transport_cost = actual_transport_cost
        self.actual_packaging_cost = actual_packaging_cost

    def _round_up_half(self, value: float) -> float:
        return math.ceil(value * 2) / 2

    def _is_weight_unit(self, unit: str) -> bool:
        return (unit or "").strip().lower() in WEIGHT_UNITS

    def generate_sourcing_plan(self, orders: List[MessOrder]) -> Dict[str, Any]:
        confirmed_orders = [o for o in orders if o.status.upper() == "CONFIRMED"]
        if not confirmed_orders:
            return {
                "total_mess_orders": 0,
                "total_ordered_kg": 0.0,
                "total_vegetable_weight_kg": 0.0,
                "sourcing_list": [],
                "financials": {},
            }

        aggregated: Dict[str, Dict[str, Any]] = {}
        total_revenue = 0.0

        for order in confirmed_orders:
            for item in order.items:
                total_revenue += item.quantity * item.selling_price_per_unit
                if item.item_id not in aggregated:
                    aggregated[item.item_id] = {
                        "item_id": item.item_id,
                        "name_bn": item.name_bn,
                        "unit": item.unit,
                        "ordered_qty": 0.0,
                        "farmer_cost_per_unit": item.farmer_cost_per_unit,
                        "selling_price_per_unit": item.selling_price_per_unit,
                        "is_fragile_or_counted": item.is_fragile_or_counted,
                    }
                aggregated[item.item_id]["ordered_qty"] += item.quantity

        sourcing_list = []
        total_farmer_purchase_cost = 0.0
        total_ordered_kg = 0.0
        total_weight_kg = 0.0
        total_buffer_cost = 0.0

        for data in aggregated.values():
            ordered_qty = data["ordered_qty"]
            unit_clean = (data["unit"] or "কেজি").strip()

            if self._is_weight_unit(unit_clean):
                # শুধুমাত্র ওজনের পণ্যে ৪% ঘাটতি বাফার প্রযোজ্য
                buy_qty = self._round_up_half(ordered_qty * (1 + self.shrinkage_buffer_rate))
                if unit_clean.lower() in {"kg", "কেজি"}:
                    total_ordered_kg += ordered_qty
                    total_weight_kg += buy_qty
            elif data["is_fragile_or_counted"]:
                # ডিম বা ভঙ্গুর গণনাযোগ্য পণ্যে ২% বাফারসহ পূর্ণসংখ্যা
                buy_qty = float(math.ceil(ordered_qty * (1 + self.breakage_buffer_rate)))
            else:
                # লাউ/পিস, শাকের আঁটি বা হালিতে ওজন বাফার ছাড়াই পূর্ণসংখ্যা
                buy_qty = float(math.ceil(ordered_qty))

            buffer_qty = max(0.0, buy_qty - ordered_qty)
            item_purchase_cost = buy_qty * data["farmer_cost_per_unit"]
            total_farmer_purchase_cost += item_purchase_cost
            total_buffer_cost += buffer_qty * data["farmer_cost_per_unit"]

            sourcing_list.append({
                "item_id": data["item_id"],
                "name_bn": data["name_bn"],
                "unit": unit_clean,
                "mess_ordered_qty": round(ordered_qty, 2),
                "buffer_qty": round(buffer_qty, 2),
                "total_to_buy_from_farmer": buy_qty,
                "estimated_purchase_cost": round(item_purchase_cost, 2),
            })

        extra_logistics = self.actual_transport_cost + self.actual_packaging_cost
        total_expense = total_farmer_purchase_cost + extra_logistics
        gross_margin = total_revenue - total_expense

        return {
            "total_mess_orders": len(confirmed_orders),
            "total_ordered_kg": round(total_ordered_kg, 2),
            "total_vegetable_weight_kg": round(total_weight_kg, 2),
            "sourcing_list": sourcing_list,
            "financials": {
                "total_mess_revenue": round(total_revenue, 2),
                "total_farmer_purchase": round(total_farmer_purchase_cost, 2),
                "transport_cost": round(self.actual_transport_cost, 2),
                "packaging_cost": round(self.actual_packaging_cost, 2),
                "shrinkage_buffer_cost": round(total_buffer_cost, 2),
                "total_expense": round(total_expense, 2),
                "net_profit": round(gross_margin, 2),
                "profit_margin_percent": round((gross_margin / total_revenue) * 100, 2) if total_revenue > 0 else 0.0,
            },
        }

    def format_admin_telegram_summary(self, plan: Dict[str, Any]) -> str:
        if plan.get("total_mess_orders", 0) == 0:
            return "আজ কোনো কনফার্মড মেস অর্ডার নেই।"

        lines = [
            f"📦 ভোরের বাজার তালিকা (মোট মেস: {plan['total_mess_orders']}টি)",
            "----------------------------------------",
        ]
        for item in plan["sourcing_list"]:
            lines.append(
                f"• {item['name_bn']}: মেস অর্ডার {item['mess_ordered_qty']:g} {item['unit']} "
                f"-> কিনতে হবে {item['total_to_buy_from_farmer']:g} {item['unit']} "
                f"(ক্রয়মূল্য: {item['estimated_purchase_cost']}৳)"
            )

        fin = plan["financials"]
        lines.extend([
            "----------------------------------------",
            f"💰 মোট বিক্রয় বিল: {fin['total_mess_revenue']} টাকা",
            f"🌾 পাইকারি ক্রয়মূল্য: {fin['total_farmer_purchase']} টাকা",
            f"📊 পণ্যের মোট মার্জিন (গাড়িভাড়া বাদে): {fin['net_profit']} টাকা ({fin['profit_margin_percent']}%)",
        ])
        return "\n".join(lines)


async def generate_farmer_sourcing_list() -> Dict[str, float]:
    """routes_admin.py থেকে কল হওয়া ৪% বাফারসহ ডেটাবেজ সোর্সিং লিস্ট"""
    raw_totals: Dict[str, Dict[str, Any]] = {}
    async with AsyncSessionLocal() as session:
        stmt = (
            select(Order)
            .options(selectinload(Order.items).selectinload(DBOrderItem.product))
            .where(Order.order_status.in_(["Pending", "Confirmed"]))
        )
        orders = (await session.execute(stmt)).scalars().all()
        for ord_obj in orders:
            for it in ord_obj.items:
                if it.product is None:
                    continue
                unit = (it.product.unit or "কেজি").strip()
                label = f"{it.product.name_bn} ({unit})"
                if label not in raw_totals:
                    raw_totals[label] = {
                        "qty": 0.0,
                        "unit": unit,
                        "is_egg": "ডিম" in it.product.name_bn,
                    }
                raw_totals[label]["qty"] += it.quantity

    service = SourcingService()
    buffered_totals: Dict[str, float] = {}
    for label, info in raw_totals.items():
        qty = info["qty"]
        if service._is_weight_unit(info["unit"]):
            buffered_totals[label] = service._round_up_half(qty * (1 + service.shrinkage_buffer_rate))
        elif info["is_egg"]:
            buffered_totals[label] = float(math.ceil(qty * (1 + service.breakage_buffer_rate)))
        else:
            buffered_totals[label] = float(math.ceil(qty))

    return buffered_totals


async def lock_nightly_orders_and_notify() -> str:
    """workers/scheduler.py থেকে রাত ১২:০১ মিনিটে কল হওয়া ফাংশন"""
    bd_now = settings.get_bd_time()
    target_delivery_date = (
        bd_now if (0 <= bd_now.hour < 6) else (bd_now + timedelta(days=1))
    ).strftime("%Y-%m-%d")

    async with AsyncSessionLocal() as session:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.mess),
                selectinload(Order.items).selectinload(DBOrderItem.product),
            )
            .where(Order.order_status.in_(["Pending", "Confirmed"]))
        )
        db_orders = (await session.execute(stmt)).scalars().all()

        mess_orders: List[MessOrder] = []
        for o in db_orders:
            o.order_status = "Confirmed"
            mapped_items = [
                OrderItem(
                    item_id=str(it.product_id),
                    name_bn=it.product.name_bn,
                    unit=it.product.unit,
                    quantity=it.quantity,
                    selling_price_per_unit=it.unit_price,
                    farmer_cost_per_unit=it.product.farmer_buy_price,
                    is_fragile_or_counted=("ডিম" in it.product.name_bn),
                )
                for it in o.items
                if it.product is not None
            ]
            mess_orders.append(
                MessOrder(
                    order_id=o.order_code,
                    mess_name=o.mess.mess_name if o.mess else "মেস",
                    zone=o.mess.zone if o.mess else "খুলনা",
                    address=o.mess.full_address if o.mess else "খুলনা",
                    phone=o.mess.phone if o.mess else "",
                    items=mapped_items,
                    status="CONFIRMED",
                )
            )

        service = SourcingService()
        plan = service.generate_sourcing_plan(mess_orders)

        # দৈনিক বাজার সংগ্রহের প্রকৃত হিসাব খাতায় (DailySourcingLog) সংরক্ষণ
        if plan.get("total_mess_orders", 0) > 0:
            fin = plan["financials"]
            existing_log = (
                await session.execute(
                    select(DailySourcingLog).where(DailySourcingLog.date == target_delivery_date)
                )
            ).scalar_one_or_none()

            if existing_log:
                existing_log.total_ordered_kg = plan["total_ordered_kg"]
                existing_log.total_bought_kg = plan["total_vegetable_weight_kg"]
                existing_log.farmer_purchase_cost = fin["total_farmer_purchase"]
                existing_log.transport_cost = 0.0
                existing_log.packaging_cost = 0.0
                existing_log.shrinkage_loss = fin["shrinkage_buffer_cost"]
                existing_log.total_revenue = fin["total_mess_revenue"]
                existing_log.net_profit = fin["net_profit"]
            else:
                session.add(
                    DailySourcingLog(
                        date=target_delivery_date,
                        total_ordered_kg=plan["total_ordered_kg"],
                        total_bought_kg=plan["total_vegetable_weight_kg"],
                        farmer_purchase_cost=fin["total_farmer_purchase"],
                        transport_cost=0.0,
                        packaging_cost=0.0,
                        shrinkage_loss=fin["shrinkage_buffer_cost"],
                        total_revenue=fin["total_mess_revenue"],
                        net_profit=fin["net_profit"],
                        notes=f"মোট মেস: {plan['total_mess_orders']}টি",
                    )
                )

        await session.commit()

    return service.format_admin_telegram_summary(plan)