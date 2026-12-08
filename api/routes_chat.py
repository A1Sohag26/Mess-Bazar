from collections import deque
import math
import time
import traceback

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ai_engine.llm_client import process_mess_chat
from ai_engine.tools import get_delivery_schedule_text

router = APIRouter(prefix="/api/chat", tags=["Mess Chat"])

# অ্যান্টি-স্প্যাম ও র‍্যাপিড-এডিট প্রতিরোধ সেটিংস (Gemini API খরচ সুরক্ষিত রাখে)
MAX_MESSAGE_LENGTH = 400           # প্রতিটি মেসেজে সর্বোচ্চ ৪০০ অক্ষর
MIN_COOLDOWN_SECONDS = 3.0         # পরপর দুটি মেসেজ বা এডিটের মাঝে ন্যূনতম ৩ সেকেন্ড বিরতি
MAX_MESSAGES_PER_MINUTE = 8        # প্রতি মিনিটে সর্বোচ্চ ৮টি মেসেজ বা এডিট
MAX_CONSECUTIVE_DUPLICATES = 3     # পরপর ৩ বারের বেশি একই মেসেজ পাঠালে ব্লক
BLOCK_DURATION_SECONDS = 900       # বারবার নিয়ম ভাঙলে ১৫ মিনিট (৯০০ সেকেন্ড) অটো-ব্লক

_RATE_TRACKER: dict[str, dict] = {}


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_anti_spam(client_ip: str, session_id: str, clean_message: str) -> str | None:
    """
    দ্রুত এডিট, স্প্যাম বা প্রতারণা শনাক্ত করলে বাংলা সতর্কবার্তা রিটার্ন করে (Gemini AI কল না করেই)।
    স্বাভাবিক ব্যবহারকারী হলে None রিটার্ন করে।
    """
    now_ts = time.time()
    ip_record = _RATE_TRACKER.setdefault(
        f"ip:{client_ip}",
        {
            "timestamps": deque(),
            "last_request_ts": 0.0,
            "violations": 0,
            "blocked_until": 0.0,
        },
    )
    session_record = _RATE_TRACKER.setdefault(
        f"sess:{session_id}:{client_ip}",
        {
            "last_msg": "",
            "repeat_count": 0,
        },
    )

    # ১. সাময়িক ব্লক অবস্থায় আছে কি না তা যাচাই
    if now_ts < ip_record["blocked_until"]:
        remaining_min = max(1, int((ip_record["blocked_until"] - now_ts) // 60) + 1)
        return f"অতিরিক্ত বা পুনরাবৃত্তিমূলক মেসেজের কারণে আপনার চ্যাট সাময়িকভাবে বন্ধ আছে। অনুগ্রহ করে {remaining_min} মিনিট পর চেষ্টা করুন।"

    # ২. প্রতিটি মেসেজে সর্বোচ্চ ৪০০ অক্ষরের সীমা যাচাই
    if len(clean_message.strip()) > MAX_MESSAGE_LENGTH:
        return f"মেসেজটি অনেক বড় হয়ে গেছে (সর্বোচ্চ {MAX_MESSAGE_LENGTH} অক্ষর)। অনুগ্রহ করে সংক্ষেপে পণ্যের তালিকা লিখুন।"

    # ৩. পরপর মেসেজ বা র‍্যাপিড-এডিটের মাঝে ৩ সেকেন্ডের কুলডাউন যাচাই
    elapsed = now_ts - ip_record["last_request_ts"]
    if ip_record["last_request_ts"] > 0 and elapsed < MIN_COOLDOWN_SECONDS:
        ip_record["violations"] += 1
        if ip_record["violations"] >= 4:
            ip_record["blocked_until"] = now_ts + BLOCK_DURATION_SECONDS
            return "অতি দ্রুত বারবার মেসেজ বা এডিট পাঠানোর কারণে আপনার চ্যাট ১৫ মিনিটের জন্য সাময়িকভাবে বন্ধ করা হয়েছে।"
        wait_sec = max(1, math.ceil(MIN_COOLDOWN_SECONDS - elapsed))
        return f"অনুগ্রহ করে নতুন মেসেজ বা এডিট পাঠানোর আগে {wait_sec} সেকেন্ড অপেক্ষা করুন।"

    # ৪. প্রতি মিনিটে সর্বোচ্চ ৮টি মেসেজ বা এডিটের সীমা যাচাই
    timestamps: deque = ip_record["timestamps"]
    while timestamps and (now_ts - timestamps[0]) > 60:
        timestamps.popleft()

    if len(timestamps) >= MAX_MESSAGES_PER_MINUTE:
        ip_record["violations"] += 1
        if ip_record["violations"] >= 3:
            ip_record["blocked_until"] = now_ts + BLOCK_DURATION_SECONDS
            return "বারবার সীমা লঙ্ঘন করায় আপনার চ্যাট ১৫ মিনিটের জন্য সাময়িকভাবে বন্ধ করা হয়েছে।"
        return "আপনি খুব দ্রুত মেসেজ পাঠাচ্ছেন। অনুগ্রহ করে ১ মিনিট অপেক্ষা করে আবার লিখুন।"

    # ৫. পরপর ৩ বারের বেশি হুবহু একই মেসেজ পাঠানো রোধ
    normalized = clean_message.strip().lower()
    if normalized == session_record["last_msg"]:
        session_record["repeat_count"] += 1
    else:
        session_record["last_msg"] = normalized
        session_record["repeat_count"] = 1

    if session_record["repeat_count"] > MAX_CONSECUTIVE_DUPLICATES:
        ip_record["violations"] += 1
        if ip_record["violations"] >= 3:
            ip_record["blocked_until"] = now_ts + BLOCK_DURATION_SECONDS
            return "একই মেসেজ বারবার পাঠানোর কারণে আপনার চ্যাট ১৫ মিনিটের জন্য সাময়িকভাবে বন্ধ করা হয়েছে।"
        return "আপনি একই মেসেজ বারবার পাঠাচ্ছেন। অর্ডার করতে চাইলে অনুগ্রহ করে পণ্যের তালিকা লিখুন।"

    ip_record["last_request_ts"] = now_ts
    timestamps.append(now_ts)
    return None


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=4, max_length=100, description="ব্রাউজারের ইউনিক সেশন আইডি")
    mess_name: str | None = Field(default=None, max_length=100, description="মেস বা স্টুডেন্টের নাম")
    zone: str | None = Field(default=None, max_length=100, description="ডেলিভারি এলাকা ও ঠিকানা")
    address: str | None = Field(default=None, max_length=250, description="বিস্তারিত ঠিকানা")
    message: str = Field(..., min_length=1, max_length=2000)
    edit_turn_index: int | None = Field(default=None, ge=0, description="এডিট করা মেসেজের ইনডেক্স")


class ChatResponse(BaseModel):
    reply: str
    delivery_slot: str
    is_next_cycle: bool


@router.post("/message", response_model=ChatResponse)
async def handle_mess_message(payload: ChatRequest, request: Request):
    _, delivery_slot, is_next_cycle = get_delivery_schedule_text()

    # আইপি ও সেশন আইডি মিলিয়ে র‍্যাপিড-এডিট এবং স্প্যাম যাচাই (AI কল করার আগেই)
    client_ip = _get_client_ip(request)
    spam_warning = _check_anti_spam(client_ip, payload.session_id, payload.message)
    if spam_warning:
        return ChatResponse(
            reply=spam_warning,
            delivery_slot=delivery_slot,
            is_next_cycle=is_next_cycle,
        )

    try:
        ai_reply = await process_mess_chat(
            session_id=payload.session_id,
            mess_name=payload.mess_name.strip() if payload.mess_name else None,
            zone=payload.zone.strip() if payload.zone else None,
            user_message=payload.message.strip(),
            delivery_slot=delivery_slot,
            edit_turn_index=payload.edit_turn_index,
        )
        return ChatResponse(
            reply=ai_reply,
            delivery_slot=delivery_slot,
            is_next_cycle=is_next_cycle,
        )
    except Exception:
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail="AI অ্যাসিস্ট্যান্টের সাথে সংযোগে সমস্যা হচ্ছে। অনুগ্রহ করে .env ফাইলে GEMINI_API_KEY ও ইন্টারনেট সংযোগ পরীক্ষা করুন।",
        )