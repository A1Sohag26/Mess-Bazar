import json
import os
import secrets
import smtplib
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

try:
    from database.models import DAILY_MAX_ORDERS_PER_PHONE, fetch_live_prices_from_db, save_order_to_db
    DB_CONNECTED = True
except ImportError:
    DAILY_MAX_ORDERS_PER_PHONE = 10
    DB_CONNECTED = False

BN_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
BN_MONTHS = {
    1: "জানুয়ারি", 2: "ফেব্রুয়ারি", 3: "মার্চ", 4: "এপ্রিল",
    5: "মে", 6: "জুন", 7: "জুলাই", 8: "আগস্ট",
    9: "সেপ্টেম্বর", 10: "অক্টোবর", 11: "নভেম্বর", 12: "ডিসেম্বর",
}
BN_WEEKDAYS = {
    0: "সোমবার", 1: "মঙ্গলবার", 2: "বুধবার", 3: "বৃহস্পতিবার",
    4: "শুক্রবার", 5: "শনিবার", 6: "রবিবার",
}


def get_delivery_schedule_text() -> tuple[str, str, bool]:
    """বর্তমান সময় অনুযায়ী ডেলিভারির সঠিক বাংলা তারিখ ও শিডিউল রিটার্ন করে"""
    now = datetime.now(ZoneInfo("Asia/Dhaka"))
    delivery_dt = now + timedelta(days=1)
    is_post_midnight = 0 <= now.hour < 6

    today_bn = f"{str(now.day).translate(BN_DIGITS)} {BN_MONTHS[now.month]}"
    deliv_bn = f"{str(delivery_dt.day).translate(BN_DIGITS)} {BN_MONTHS[delivery_dt.month]} ({BN_WEEKDAYS[delivery_dt.weekday()]})"

    if is_post_midnight:
        slot_text = (
            f"পরবর্তী দিনের সকালের ডেলিভারি শিডিউল — {deliv_bn} সকালে "
            f"(রাত ১২:০০টার পর অর্ডার হওয়ায় আজ {today_bn} সকালে নয়)"
        )
    else:
        slot_text = f"আগামীকাল {deliv_bn} সকালের ডেলিভারি শিডিউল"

    return deliv_bn, slot_text, is_post_midnight


# শুধুমাত্র বাংলা ও বাংলিশ নাম চেনার জন্য ডাকনাম (কোনো স্থায়ী বা ডিফল্ট দাম নেই)
ITEM_ALIASES = {
    "আলু": ["alu", "potato", "আলু"],
    "পেঁয়াজ": ["peyaj", "piyaj", "onion", "পেঁয়াজ", "পিয়াজ", "পেয়াজ"],
    "ফার্মের ডিম": ["dim", "egg", "ডিম", "ফার্মের ডিম"],
    "পটল": ["potol", "পটল"],
    "বেগুন": ["begun", "brinjal", "বেগুন"],
    "কাঁচামরিচ": ["morich", "kachamorich", "chili", "মরিচ", "কাঁচামরিচ"],
    "পেঁপে": ["pepe", "papaya", "পেঁপে"],
    "রসুন": ["rosun", "garlic", "রসুন"],
    "আদা": ["ada", "ginger", "আদা"],
}


def get_current_prices() -> Dict[str, Any]:
    """শুধুমাত্র অ্যাডমিন প্যানেল থেকে সেভ করা লাইভ বাজারদর রিটার্ন করে।"""
    if DB_CONNECTED:
        live = fetch_live_prices_from_db()
        if live:
            for item_name, info in live.items():
                default_aliases = ITEM_ALIASES.get(item_name, [])
                merged_aliases = list(set(info.get("aliases", []) + default_aliases))
                info["aliases"] = merged_aliases
            return live
    return {}


def format_prices_for_prompt() -> str:
    """প্রম্পটে দেখানোর জন্য লাইভ দাম সাজায়; দাম সেট না থাকলে স্পষ্ট নির্দেশনা দেয়।"""
    prices = get_current_prices()
    if not prices:
        return (
            "আজকের বাজারদর এখনো অ্যাডমিন প্যানেল থেকে আপডেট করা হয়নি। "
            "কাস্টমার দাম জানতে চাইলে বা অর্ডার দিতে চাইলে কোনো দাম অনুমান না করে বিনয়ের সাথে বলবে: "
            "'আজকের বাজারদর এখনো আপডেট করা হয়নি, তবে আপনার প্রয়োজনীয় পণ্যের তালিকা ও পরিমাণ দিলে অর্ডারটি লিখে রাখা হবে এবং আজকের বাজারদর অনুযায়ী মোট দাম শীঘ্রই কল করে জানিয়ে দেওয়া হবে।'"
        )

    lines = []
    for item, info in prices.items():
        lines.append(f"- {item}: {info['price']} টাকা / {info['unit']}")
    return "\n".join(lines)


def _match_item_name(user_item: str, prices: Dict[str, Any]) -> str | None:
    """বাংলা বা বাংলিশ নাম থেকে মূল পণ্যের নাম খুঁজে বের করে।"""
    clean_name = user_item.strip().lower()
    if not clean_name:
        return None
    for standard_name, info in prices.items():
        aliases = [a.lower() for a in info.get("aliases", [])]
        if clean_name == standard_name.lower() or clean_name in aliases:
            return standard_name
    for standard_name, info in prices.items():
        if clean_name in standard_name.lower() or standard_name.lower() in clean_name:
            return standard_name
    return None


def _extract_raw_items(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """কাস্টমারের দেওয়া পণ্যের নাম ও পরিমাণ তালিকা আকারে বের করে।"""
    extracted = []
    for entry in items or []:
        if isinstance(entry, dict):
            raw_name = str(entry.get("name") or entry.get("item") or "").strip()
            try:
                qty = float(entry.get("quantity") or entry.get("qty") or 0)
            except (TypeError, ValueError):
                qty = 0.0
        else:
            raw_name = str(getattr(entry, "name", "")).strip()
            qty = float(getattr(entry, "quantity", 0) or 0)
        if raw_name and qty > 0:
            extracted.append({"name": raw_name, "quantity": qty})
    return extracted


def calculate_order_bill(items: list[dict]) -> str:
    """
    অ্যাডমিন প্যানেলের লাইভ দাম অনুযায়ী বিল হিসাব করে।
    items প্যারামিটারটি অবশ্যই ডিকশনারির লিস্ট হবে, যেমন: [{"name": "আলু", "quantity": 5}, {"name": "পেঁয়াজ", "quantity": 2}]
    """
    prices = get_current_prices()
    raw_items = _extract_raw_items(items)

    if not prices:
        pending_breakdown = [
            {
                "item": entry["name"],
                "quantity": entry["quantity"],
                "unit": "নির্ধারিতব্য",
                "unit_price": 0.0,
                "subtotal": 0.0,
            }
            for entry in raw_items
        ]
        return json.dumps({
            "status": "price_pending",
            "items_breakdown": pending_breakdown,
            "total_bill_bdt": 0.0,
            "message": "আজকের বাজারদর এখনো আপডেট করা হয়নি। নাম, ঠিকানা ও ১১ ডিজিটের মোবাইল নম্বর নিয়ে অর্ডারটি কনফার্ম করে রাখুন; আজকের বাজারদর অনুযায়ী মোট দাম শীঘ্রই কল করে জানিয়ে দেওয়া হবে।",
        }, ensure_ascii=False)

    breakdown = []
    total_amount = 0.0
    unavailable = []

    for entry in raw_items:
        raw_name = entry["name"]
        qty = entry["quantity"]
        matched_name = _match_item_name(raw_name, prices)
        if not matched_name:
            unavailable.append(raw_name)
            continue

        unit_price = prices[matched_name]["price"]
        unit = prices[matched_name]["unit"]
        subtotal = round(unit_price * qty, 2)
        total_amount += subtotal

        breakdown.append({
            "item": matched_name,
            "quantity": qty,
            "unit": unit,
            "unit_price": unit_price,
            "subtotal": subtotal,
        })

    result = {
        "status": "calculated",
        "items_breakdown": breakdown,
        "total_bill_bdt": round(total_amount, 2),
        "unavailable_items": unavailable,
        "note": "ডেলিভারি চার্জ ফ্রি (মেস বাল্ক অর্ডার সুবিধা)",
    }
    return json.dumps(result, ensure_ascii=False)


def place_mess_order(
    mess_name: str,
    area: str,
    phone: str,
    items: list[dict],
    notes: str = "",
) -> str:
    """
    সব তথ্য যাচাই করে চূড়ান্ত অর্ডার ডেটাবেজে সেভ করে এবং ৬ সংখ্যার পিন তৈরি করে।
    items প্যারামিটারটি অবশ্যই ডিকশনারির লিস্ট হবে, যেমন: [{"name": "আলু", "quantity": 5}]
    """
    clean_phone = phone.strip()
    if len(clean_phone) < 11:
        return json.dumps({"status": "error", "message": "সঠিক ১১ ডিজিটের মোবাইল নম্বর প্রয়োজন।"}, ensure_ascii=False)

    bill_data = json.loads(calculate_order_bill(items))
    is_price_pending = bill_data.get("status") == "price_pending"

    if not bill_data.get("items_breakdown"):
        return json.dumps({"status": "error", "message": "তালিকার কোনো বৈধ পণ্য পাওয়া যায়নি।"}, ensure_ascii=False)

    now_bd = datetime.now(ZoneInfo("Asia/Dhaka"))
    order_id = f"KHL-{now_bd.strftime('%m%d%H%M%S')}-{secrets.randbelow(900) + 100}"
    clean_notes = notes.strip()
    if is_price_pending:
        clean_notes = f"[দাম জানানো বাকি - কল করে জানাতে হবে] {clean_notes}".strip()

    order_record = {
        "order_id": order_id,
        "timestamp": now_bd.isoformat(),
        "mess_name": mess_name.strip(),
        "area": area.strip(),
        "phone": clean_phone,
        "items": bill_data["items_breakdown"],
        "total_bill_bdt": bill_data["total_bill_bdt"],
        "notes": clean_notes,
        "payment_method": "Cash on Delivery",
        "status": "Price Pending" if is_price_pending else "Confirmed",
    }

    review_pin = "TEST01"
    if DB_CONNECTED:
        try:
            review_pin = save_order_to_db(order_record)
        except ValueError as limit_err:
            return json.dumps({"status": "limit_reached", "message": str(limit_err)}, ensure_ascii=False)
        except Exception as db_err:
            print(f"[DB Error] Order save failed: {db_err}")
            return json.dumps({"status": "error", "message": f"ডেটাবেজ ত্রুটি: {db_err}"}, ensure_ascii=False)
    else:
        backup_file = "test_orders.json"
        existing = []
        if os.path.exists(backup_file):
            with open(backup_file, "r", encoding="utf-8") as f:
                try:
                    existing = json.load(f)
                except json.JSONDecodeError:
                    existing = []

        today_prefix = now_bd.strftime("%Y-%m-%d")
        today_count = sum(
            1
            for rec in existing
            if rec.get("phone") == clean_phone and str(rec.get("timestamp", "")).startswith(today_prefix)
        )
        if today_count >= DAILY_MAX_ORDERS_PER_PHONE:
            return json.dumps({
                "status": "limit_reached",
                "message": f"নিরাপত্তা ও স্প্যাম প্রতিরোধের স্বার্থে একই মোবাইল নম্বর থেকে একদিনে সর্বোচ্চ {DAILY_MAX_ORDERS_PER_PHONE}টির বেশি অর্ডার বা পিন তৈরি করা যায় না। অনুগ্রহ করে আগামীকাল আবার চেষ্টা করুন।",
            }, ensure_ascii=False)

        order_record["review_pin"] = review_pin
        existing.append(order_record)
        with open(backup_file, "w", encoding="utf-8") as f:
            json.dump(existing, f, ensure_ascii=False, indent=2)

    deliv_bn, slot_text, is_post_midnight = get_delivery_schedule_text()
    delivery_phrase = (
        f"রাত ১২:০০টার পর অর্ডার হওয়ায় আজ সকালে নয়, পরবর্তী দিনের সকালের ডেলিভারি শিডিউলে ({deliv_bn} সকালে)"
        if is_post_midnight
        else f"আগামীকাল {deliv_bn} সকালের ডেলিভারি শিডিউলে"
    )

    if is_price_pending:
        return json.dumps({
            "status": "success",
            "order_id": order_id,
            "delivery_pin": f"#{review_pin}",
            "review_pin": f"#{review_pin}",
            "total_bill_bdt": "দাম নির্ধারিতব্য",
            "delivery_window": slot_text,
            "message": f"আপনার পণ্যের তালিকাটি গ্রহণ করা হয়েছে (অর্ডার আইডি: {order_id}, পিন: #{review_pin})। আজকের বাজারদর অনুযায়ী মোট দাম শীঘ্রই কল বা SMS করে জানিয়ে দেওয়া হবে এবং {delivery_phrase} ডেলিভারি করা হবে।",
        }, ensure_ascii=False)

    return json.dumps({
        "status": "success",
        "order_id": order_id,
        "delivery_pin": f"#{review_pin}",
        "review_pin": f"#{review_pin}",
        "total_bill_bdt": bill_data["total_bill_bdt"],
        "delivery_window": slot_text,
        "message": f"অর্ডার সফলভাবে কনফার্ম হয়েছে এবং {delivery_phrase} ডেলিভারি করা হবে। পণ্য হাতে পাওয়ার পর ডেলিভারি যাচাই ও রিভিউ দিতে পিন #{review_pin} সংরক্ষণ করুন।",
    }, ensure_ascii=False)


def send_complaint_email_to_admin(
    mess_name: str,
    area: str,
    phone: str,
    complaint_text: str,
    order_pin: str = "",
) -> bool:
    """অ্যাডমিনের Gmail-এ কাস্টমারের অভিযোগ ও ফোন নম্বর পাঠায়।"""
    admin_email = os.getenv("ADMIN_GMAIL", "").strip()
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()

    if not admin_email or not app_password:
        print("[Warning] ADMIN_GMAIL বা GMAIL_APP_PASSWORD সেট করা নেই।")
        return False

    now_str = datetime.now(ZoneInfo("Asia/Dhaka")).strftime("%I:%M %p, %d %B %Y")
    subject = f"[Mess Bazar অভিযোগ] {mess_name} ({area}) - {phone}"

    body = f"""Mess Bazar-এ নতুন একটি কাস্টমার অভিযোগ এসেছে:

- মেস বা স্টুডেন্টের নাম: {mess_name}
- এলাকা ও ঠিকানা: {area}
- মোবাইল নম্বর: {phone}
- অর্ডার/ডেলিভারি পিন: {order_pin if order_pin else "দেওয়া হয়নি"}
- সময়: {now_str}

অভিযোগের বিবরণ:
{complaint_text}
"""

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = admin_email
    msg["To"] = admin_email

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
            server.login(admin_email, app_password)
            server.send_message(msg)
        print(f"[Email Sent] অভিযোগ ইমেইল পাঠানো হয়েছে: {admin_email}")
        return True
    except Exception as mail_err:
        print(f"[Email Error] Gmail পাঠানো যায়নি: {mail_err}")
        return False


def report_customer_complaint(
    mess_name: str,
    area: str,
    phone: str,
    complaint_text: str,
    order_pin: str = "",
) -> str:
    """
    কাস্টমারের কোনো অভিযোগ (যেমন তরকারিতে পোকা, পচা সবজি, কম ওজন বা ডেলিভারি সমস্যা) সেভ করে এবং অ্যাডমিনের Gmail-এ পাঠায়।
    """
    complaint_record = {
        "timestamp": datetime.now(ZoneInfo("Asia/Dhaka")).isoformat(),
        "mess_name": mess_name.strip(),
        "area": area.strip(),
        "phone": phone.strip(),
        "order_pin": order_pin.strip(),
        "complaint_text": complaint_text.strip(),
    }

    backup_file = "complaints_log.json"
    existing = []
    if os.path.exists(backup_file):
        with open(backup_file, "r", encoding="utf-8") as f:
            try:
                existing = json.load(f)
            except json.JSONDecodeError:
                existing = []

    existing.append(complaint_record)
    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    mail_sent = send_complaint_email_to_admin(
        mess_name=complaint_record["mess_name"],
        area=complaint_record["area"],
        phone=complaint_record["phone"],
        complaint_text=complaint_record["complaint_text"],
        order_pin=complaint_record["order_pin"],
    )

    return json.dumps({
        "status": "recorded",
        "email_sent": mail_sent,
        "message": "অভিযোগটি সংরক্ষণ করা হয়েছে এবং কাস্টমার সাপোর্টে পাঠানো হয়েছে।",
    }, ensure_ascii=False)