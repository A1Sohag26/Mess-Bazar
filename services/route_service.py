import math
from collections import defaultdict
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database.connection import AsyncSessionLocal
from database.models import Order, OrderItem as DBOrderItem
from services.sourcing_service import MessOrder


class RouteService:
    """
    খুলনার মেস জোনগুলোকে ভৌগোলিক ক্রম অনুযায়ী সাজিয়ে
    ডেলিভারি ম্যানের জন্য সর্বনিম্ন খরচের রুট প্ল্যান তৈরি করে।
    """

    # দক্ষিণ খুলনা (রূপসা/নিরালা/গল্লামারী) থেকে উত্তর খুলনা (দৌলতপুর/কুয়েট গেট) পর্যন্ত ধারাবাহিক রুট ক্রম
    DEFAULT_ZONE_PRIORITY: Dict[str, int] = {
        "rupsha": 1,
        "রূপসা": 1,
        "tutpara": 2,
        "টুটপাড়া": 2,
        "nirala": 3,
        "নিরালা": 3,
        "gollamari": 4,
        "গল্লামারী": 4,
        "zero point & ku gate": 5,
        "zero point": 5,
        "ku gate": 5,
        "জিরো পয়েন্ট ও কু গেট": 5,
        "জিরো পয়েন্ট": 5,
        "shib bari & moylapota": 6,
        "shib bari": 6,
        "moylapota": 6,
        "শিববাড়ি ও ময়লাপোতা": 6,
        "শিববাড়ী ও ময়লাপোতা": 6,
        "sonadanga": 7,
        "সোনাডাঙ্গা": 7,
        "boyra": 8,
        "বয়রা": 8,
        "mujgunni": 9,
        "মুজগুন্নি": 9,
        "khalishpur": 10,
        "খালিশপুর": 10,
        "natun rasta & boikali": 11,
        "natun rasta": 11,
        "boikali": 11,
        "নতুন রাস্তা ও বৈকালী": 11,
        "daulatpur": 12,
        "দৌলতপুর": 12,
        "kuet gate & fulbarigate": 13,
        "kuet gate": 13,
        "fulbarigate": 13,
        "কুয়েট গেট ও ফুলবাড়ীগেট": 13,
        "কুয়েট গেট": 13,
    }

    # একই এলাকার ইংরেজি ও বাংলা নামকে এক গ্রুপে রাখার মানক নাম
    CANONICAL_ZONE_LABELS: Dict[str, str] = {
        "rupsha": "Rupsha (রূপসা)",
        "রূপসা": "Rupsha (রূপসা)",
        "tutpara": "Tutpara (টুটপাড়া)",
        "টুটপাড়া": "Tutpara (টুটপাড়া)",
        "nirala": "Nirala (নিরালা)",
        "নিরালা": "Nirala (নিরালা)",
        "gollamari": "Gollamari (গল্লামারী)",
        "গল্লামারী": "Gollamari (গল্লামারী)",
        "zero point & ku gate": "Zero Point & KU Gate (জিরো পয়েন্ট ও কু গেট)",
        "zero point": "Zero Point & KU Gate (জিরো পয়েন্ট ও কু গেট)",
        "ku gate": "Zero Point & KU Gate (জিরো পয়েন্ট ও কু গেট)",
        "জিরো পয়েন্ট ও কু গেট": "Zero Point & KU Gate (জিরো পয়েন্ট ও কু গেট)",
        "জিরো পয়েন্ট": "Zero Point & KU Gate (জিরো পয়েন্ট ও কু গেট)",
        "shib bari & moylapota": "Shib Bari & Moylapota (শিববাড়ী ও ময়লাপোতা)",
        "shib bari": "Shib Bari & Moylapota (শিববাড়ী ও ময়লাপোতা)",
        "moylapota": "Shib Bari & Moylapota (শিববাড়ী ও ময়লাপোতা)",
        "শিববাড়ি ও ময়লাপোতা": "Shib Bari & Moylapota (শিববাড়ী ও ময়লাপোতা)",
        "শিববাড়ী ও ময়লাপোতা": "Shib Bari & Moylapota (শিববাড়ী ও ময়লাপোতা)",
        "sonadanga": "Sonadanga (সোনাডাঙ্গা)",
        "সোনাডাঙ্গা": "Sonadanga (সোনাডাঙ্গা)",
        "boyra": "Boyra (বয়রা)",
        "বয়রা": "Boyra (বয়রা)",
        "mujgunni": "Mujgunni (মুজগুন্নি)",
        "মুজগুন্নি": "Mujgunni (মুজগুন্নি)",
        "khalishpur": "Khalishpur (খালিশপুর)",
        "খালিশপুর": "Khalishpur (খালিশপুর)",
        "natun rasta & boikali": "Natun Rasta & Boikali (নতুন রাস্তা ও বৈকালী)",
        "natun rasta": "Natun Rasta & Boikali (নতুন রাস্তা ও বৈকালী)",
        "boikali": "Natun Rasta & Boikali (নতুন রাস্তা ও বৈকালী)",
        "নতুন রাস্তা ও বৈকালী": "Natun Rasta & Boikali (নতুন রাস্তা ও বৈকালী)",
        "daulatpur": "Daulatpur (দৌলতপুর)",
        "দৌলতপুর": "Daulatpur (দৌলতপুর)",
        "kuet gate & fulbarigate": "KUET Gate & Fulbarigate (কুয়েট গেট ও ফুলবাড়ীগেট)",
        "kuet gate": "KUET Gate & Fulbarigate (কুয়েট গেট ও ফুলবাড়ীগেট)",
        "fulbarigate": "KUET Gate & Fulbarigate (কুয়েট গেট ও ফুলবাড়ীগেট)",
        "কুয়েট গেট ও ফুলবাড়ীগেট": "KUET Gate & Fulbarigate (কুয়েট গেট ও ফুলবাড়ীগেট)",
        "কুয়েট গেট": "KUET Gate & Fulbarigate (কুয়েট গেট ও ফুলবাড়ীগেট)",
    }

    def __init__(self, max_van_capacity_kg: float = 250.0):
        self.max_van_capacity_kg = max_van_capacity_kg

    @classmethod
    def normalize_zone(cls, zone: str) -> str:
        return (zone or "").strip().lower()

    @classmethod
    def get_zone_label(cls, zone: str) -> str:
        clean = (zone or "").strip()
        if not clean:
            return "অন্যান্য এলাকা"
        return cls.CANONICAL_ZONE_LABELS.get(clean.lower(), clean)

    def build_delivery_route(self, orders: List[MessOrder]) -> Dict[str, Any]:
        confirmed_orders = [o for o in orders if o.status.upper() == "CONFIRMED"]

        sorted_orders = sorted(
            confirmed_orders,
            key=lambda o: (
                self.DEFAULT_ZONE_PRIORITY.get(self.normalize_zone(o.zone), 99),
                o.address.strip().lower(),
            ),
        )

        route_stops = []
        zone_summary: Dict[str, Dict[str, Any]] = {}
        total_delivery_weight_kg = 0.0

        for idx, order in enumerate(sorted_orders, start=1):
            order_weight = 0.0
            for item in order.items:
                u = item.unit.strip().lower()
                if u in {"kg", "কেজি"}:
                    order_weight += item.quantity
                elif u in {"gm", "gram", "গ্রাম"}:
                    order_weight += item.quantity / 1000.0

            order_bill = sum(
                item.quantity * item.selling_price_per_unit for item in order.items
            )
            total_delivery_weight_kg += order_weight

            zone_key = self.get_zone_label(order.zone)
            if zone_key not in zone_summary:
                zone_summary[zone_key] = {"mess_count": 0, "total_kg": 0.0, "total_cash_to_collect": 0.0}
            zone_summary[zone_key]["mess_count"] += 1
            zone_summary[zone_key]["total_kg"] = round(zone_summary[zone_key]["total_kg"] + order_weight, 2)
            zone_summary[zone_key]["total_cash_to_collect"] = round(
                zone_summary[zone_key]["total_cash_to_collect"] + order_bill, 2
            )

            route_stops.append({
                "stop_number": idx,
                "order_id": order.order_id,
                "zone": zone_key,
                "mess_name": order.mess_name,
                "address": order.address,
                "phone": order.phone,
                "bag_weight_kg": round(order_weight, 2),
                "cash_to_collect": round(order_bill, 2),
                "items_summary": [
                    f"{i.name_bn}: {i.quantity:g} {i.unit}" for i in order.items
                ],
            })

        trips_needed = (
            math.ceil(total_delivery_weight_kg / self.max_van_capacity_kg)
            if total_delivery_weight_kg > 0
            else 0
        )

        return {
            "total_stops": len(route_stops),
            "total_weight_kg": round(total_delivery_weight_kg, 2),
            "estimated_easybike_trips": trips_needed,
            "zone_breakdown": zone_summary,
            "stops": route_stops,
        }


async def get_zone_wise_orders() -> Dict[str, List[Dict[str, Any]]]:
    """routes_admin.py এবং delivery.html-এর জন্য এলাকাভিত্তিক অর্ডার তালিকা"""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    zone_rank: Dict[str, int] = {}

    async with AsyncSessionLocal() as session:
        stmt = (
            select(Order)
            .options(
                selectinload(Order.mess),
                selectinload(Order.items).selectinload(DBOrderItem.product),
            )
            .where(Order.order_status.in_(["Pending", "Confirmed", "Delivered"]))
            .order_by(Order.id.desc())
        )
        orders = (await session.execute(stmt)).scalars().all()
        for o in orders:
            raw_zone = o.mess.zone if o.mess else "অন্যান্য"
            zone_label = RouteService.get_zone_label(raw_zone)
            zone_rank[zone_label] = RouteService.DEFAULT_ZONE_PRIORITY.get(
                RouteService.normalize_zone(raw_zone), 99
            )

            items_text = ", ".join(
                f"{it.product.name_bn} {it.quantity:g} {it.product.unit}"
                for it in o.items
                if it.product is not None
            )
            grouped[zone_label].append({
                "id": o.id,
                "order_code": o.order_code,
                "mess_name": o.mess.mess_name if o.mess else "মেস",
                "phone": o.mess.phone if o.mess else "",
                "address": o.mess.full_address if o.mess else raw_zone,
                "delivery_date": o.delivery_date,
                "items_summary": items_text or "মেস বাজার",
                "total_amount": o.total_amount,
                "order_status": o.order_status,
            })

    sorted_zones = sorted(grouped.keys(), key=lambda z: zone_rank.get(z, 99))
    return {z: grouped[z] for z in sorted_zones}