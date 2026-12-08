import time
import uuid
from collections import defaultdict
from datetime import timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from config.security import check_rate_limit
from config.settings import settings
from database.connection import AsyncSessionLocal
from database.models import Order, OrderItem, VerifiedReview, verify_review_pin

router = APIRouter(prefix="/api/reviews", tags=["Verified Reviews"])

UPLOAD_DIR = Path("frontend/uploads/reviews")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_BYTES = 150 * 1024  # সর্বোচ্চ ১৫০ কেবি

MIME_MAP = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

VISION_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
]

# ভুল পিন দেওয়ার বিরুদ্ধে সুরক্ষা (১৫ মিনিটে সর্বোচ্চ ৫ বার ভুল পিনের সুযোগ)
PIN_MAX_FAILURES = 5
PIN_LOCKOUT_SECONDS = 15 * 60
_FAILED_PIN_ATTEMPTS: dict[str, list[float]] = defaultdict(list)


def _get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_pin_lockout(client_ip: str) -> None:
    now = time.time()
    recent_failures = [
        ts for ts in _FAILED_PIN_ATTEMPTS.get(client_ip, [])
        if (now - ts) < PIN_LOCKOUT_SECONDS
    ]
    _FAILED_PIN_ATTEMPTS[client_ip] = recent_failures

    if len(recent_failures) >= PIN_MAX_FAILURES:
        wait_minutes = max(1, int((PIN_LOCKOUT_SECONDS - (now - recent_failures[0])) // 60) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"অনেকবার ভুল পিন দেওয়া হয়েছে। নিরাপত্তার স্বার্থে অনুগ্রহ করে {wait_minutes} মিনিট পর আবার চেষ্টা করুন।",
        )


def _record_failed_pin(client_ip: str) -> int:
    """ভুল পিন রেকর্ড করে এবং আর কয়বার চেষ্টা বাকি আছে তা রিটার্ন করে"""
    now = time.time()
    attempts = [
        ts for ts in _FAILED_PIN_ATTEMPTS.get(client_ip, [])
        if (now - ts) < PIN_LOCKOUT_SECONDS
    ]
    attempts.append(now)
    _FAILED_PIN_ATTEMPTS[client_ip] = attempts
    return max(0, PIN_MAX_FAILURES - len(attempts))


def _clear_failed_pin(client_ip: str) -> None:
    _FAILED_PIN_ATTEMPTS.pop(client_ip, None)


def _detect_image_ext(data: bytes) -> str | None:
    """ফাইলের বাইরের নাম নয়, ভেতরের আসল বাইনারি সংকেত দেখে ছবির ধরন যাচাই"""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    return None


async def _verify_produce_photo_with_ai(image_bytes: bytes, mime_type: str) -> tuple[bool, bool]:
    """
    নমনীয় নিয়মে Gemini AI দিয়ে যাচাই: শুধু স্পষ্ট অশ্লীল, সেলফি বা একদম অপ্রাসঙ্গিক ছবি আটকাবে;
    পলিথিন ব্যাগ বা কম আলোয় তোলা আসল বাজারের ছবি পাস করবে।
    """
    api_key = getattr(settings, "GEMINI_API_KEY", None)
    if not api_key:
        return True, False

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = (
            "You are a lenient photo moderator for a student mess vegetable & grocery delivery service in Bangladesh. "
            "Customers often take quick photos in dim indoor lighting, on floors, on kitchen tables, or inside black/white polythene bags. "
            "Give the customer the benefit of the doubt.\n"
            "Reply 'INVALID' ONLY if the image is clearly:\n"
            "1. Nudity, sexually explicit, violent, or offensive.\n"
            "2. A human selfie/portrait, meme, mobile screenshot, or completely unrelated object (e.g., vehicles, animals, empty wall) with NO groceries or bags.\n"
            "If it shows vegetables, fruits, eggs, spices, grocery items, polythene shopping bags, or even a dimly lit bag of groceries, reply 'VALID'.\n"
            "Reply with ONLY one word: VALID or INVALID."
        )

        for model_name in VISION_MODELS:
            try:
                response = await client.aio.models.generate_content(
                    model=model_name,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                        prompt,
                    ],
                )
                verdict = (response.text or "").strip().upper()
                if "INVALID" in verdict:
                    return False, True
                if "VALID" in verdict:
                    return True, True
                return True, False
            except Exception as model_err:
                if "NOT_FOUND" in str(model_err) or "404" in str(model_err):
                    continue
                raise

        return True, False
    except Exception:
        return True, False


@router.get("/wall")
async def get_review_wall(limit: int = 50, offset: int = 0):
    safe_limit = min(max(limit, 1), 200)
    safe_offset = max(offset, 0)
    bd_tz = ZoneInfo(settings.TIMEZONE)

    async with AsyncSessionLocal() as session:
        total_count = (
            await session.execute(
                select(func.count(VerifiedReview.id)).where(VerifiedReview.is_visible.is_(True))
            )
        ).scalar_one()

        result = await session.execute(
            select(VerifiedReview)
            .where(VerifiedReview.is_visible.is_(True))
            .order_by(VerifiedReview.id.desc())
            .offset(safe_offset)
            .limit(safe_limit + 1)
        )
        rows = result.scalars().all()
        has_more = len(rows) > safe_limit
        reviews = rows[:safe_limit]

        formatted_reviews = []
        for r in reviews:
            time_str = ""
            if r.created_at:
                utc_dt = r.created_at.replace(tzinfo=timezone.utc)
                time_str = utc_dt.astimezone(bd_tz).strftime("%d %b, %I:%M %p")
            formatted_reviews.append({
                "id": r.id,
                "mess_name": r.mess_name,
                "zone": r.zone,
                "items_bought": r.items_bought,
                "comment": r.comment,
                "image_url": r.image_url,
                "created_at": time_str,
            })
        return {
            "reviews": formatted_reviews,
            "has_more": has_more,
            "total_count": total_count,
        }


@router.post("/submit")
async def submit_pin_review(
    request: Request,
    delivery_pin: str = Form(default=""),
    comment: str = Form(default=""),
    photo: list[UploadFile] = File(default=[]),
):
    client_ip = _get_client_ip(request)
    check_rate_limit(f"pin_review_{client_ip}")
    _check_pin_lockout(client_ip)

    # ১. পিন খালি বা ৬ সংখ্যার ডিজিট না হলে যাচাই
    clean_pin = delivery_pin.replace("#", "").strip()
    if not clean_pin:
        raise HTTPException(status_code=400, detail="অনুগ্রহ করে রসিদের ৬ সংখ্যার ডেলিভারি পিন দিন।")
    if not clean_pin.isdigit() or len(clean_pin) != 6:
        remaining = _record_failed_pin(client_ip)
        raise HTTPException(
            status_code=400,
            detail=f"ডেলিভারি পিনটি অবশ্যই ৬ সংখ্যার হতে হবে (আর {remaining} বার চেষ্টা বাকি আছে)।",
        )

    # ২. মন্তব্যের দৈর্ঘ্য যাচাই (বাংলা বার্তায়)
    clean_comment = comment.strip()
    if len(clean_comment) < 3:
        raise HTTPException(status_code=400, detail="অনুগ্রহ করে কমপক্ষে ৩ অক্ষরের একটি মন্তব্য লিখুন।")
    if len(clean_comment) > 250:
        raise HTTPException(status_code=400, detail="মন্তব্যটি অনেক বড় হয়ে গেছে (সর্বোচ্চ ২৫০ অক্ষর)।")

    # ৩. ছবি দেওয়া হয়েছে কি না এবং ১টির বেশি কি না যাচাই
    if not photo or len(photo) == 0 or not photo[0].filename:
        raise HTTPException(status_code=400, detail="অনুগ্রহ করে ডেলিভারি পাওয়া সবজির একটি ছবি নির্বাচন করুন।")
    if len(photo) > 1:
        raise HTTPException(status_code=400, detail="একবারে শুধুমাত্র ১টি ছবি আপলোড করা যাবে।")

    single_photo = photo[0]

    # ৪. ডেলিভারি পিন ও পূর্ববর্তী রিভিউ যাচাই
    eligible_order = await verify_review_pin(clean_pin)
    if not eligible_order:
        remaining = _record_failed_pin(client_ip)
        if remaining == 0:
            raise HTTPException(
                status_code=429,
                detail="পরপর ৫ বার ভুল পিন দেওয়া হয়েছে। নিরাপত্তার স্বার্থে ১৫ মিনিট পর আবার চেষ্টা করুন।",
            )
        raise HTTPException(
            status_code=403,
            detail=f"পিনটি সঠিক নয় অথবা আপনার অর্ডারটি এখনো ডেলিভারি সম্পন্ন হয়নি (আর {remaining} বার চেষ্টা বাকি আছে)।",
        )

    # সঠিক পিন পাওয়া গেছে — ভুল পিনের কাউন্টার মুছে ফেলা হচ্ছে
    _clear_failed_pin(client_ip)

    # ৫. ছবির সাইজ (সর্বোচ্চ ১৫০ কেবি) ও আসল ফরম্যাট যাচাই
    file_bytes = await single_photo.read(MAX_FILE_BYTES + 1)
    if not file_bytes:
        raise HTTPException(status_code=400, detail="ছবির ফাইলটি খালি। অনুগ্রহ করে একটি বৈধ ছবি দিন।")
    if len(file_bytes) > MAX_FILE_BYTES:
        raise HTTPException(status_code=400, detail="ছবির সাইজ ১৫০ কেবির বেশি হতে পারবে না।")

    ext = _detect_image_ext(file_bytes)
    if not ext:
        raise HTTPException(status_code=400, detail="শুধুমাত্র JPG, PNG বা WEBP ছবি অনুমোদিত।")

    # ৬. নমনীয় নিয়মে Gemini AI দিয়ে ছবি যাচাই
    is_valid_photo, ai_checked = await _verify_produce_photo_with_ai(file_bytes, MIME_MAP[ext])
    if not is_valid_photo:
        raise HTTPException(
            status_code=400,
            detail="অনুগ্রহ করে ডেলিভারি পাওয়া সবজি বা বাজারের পরিষ্কার ছবি দিন। অপ্রাসঙ্গিক বা অনুপযুক্ত ছবি গ্রহণযোগ্য নয়।",
        )

    # ৭. ছবি সেভ ও ডেটাবেজে রিভিউ সংরক্ষণ
    filename = f"{uuid.uuid4().hex}{ext}"
    saved_path = UPLOAD_DIR / filename
    saved_path.write_bytes(file_bytes)

    try:
        async with AsyncSessionLocal() as session:
            res = await session.execute(
                select(Order)
                .options(
                    selectinload(Order.mess),
                    selectinload(Order.items).selectinload(OrderItem.product),
                )
                .where(Order.id == eligible_order.id)
            )
            order_obj = res.scalar_one_or_none()
            if not order_obj or order_obj.is_reviewed:
                raise HTTPException(status_code=409, detail="এই অর্ডারের রিভিউ ইতিমধ্যে জমা দেওয়া হয়েছে।")

            order_obj.is_reviewed = True

            if getattr(order_obj, "items_summary", None):
                items_summary = order_obj.items_summary
            else:
                items_summary = ", ".join(
                    f"{it.product.name_bn} {it.quantity:g} {it.product.unit}"
                    for it in order_obj.items
                    if it.product is not None
                ) or "মেস বাজার"

            session.add(
                VerifiedReview(
                    order_id=order_obj.id,
                    mess_name=order_obj.mess.mess_name if order_obj.mess else "মেস",
                    zone=order_obj.mess.zone if order_obj.mess else "খুলনা",
                    items_bought=items_summary,
                    comment=clean_comment,
                    image_url=f"/uploads/reviews/{filename}",
                    is_visible=ai_checked,
                )
            )
            await session.commit()
    except Exception:
        saved_path.unlink(missing_ok=True)
        raise

    if ai_checked:
        return {"status": "success", "message": "ধন্যবাদ! আপনার ভেরিফায়েড ফটো রিভিউ প্রকাশিত হয়েছে।"}
    return {
        "status": "pending_approval",
        "message": "ধন্যবাদ! আপনার রিভিউ জমা হয়েছে এবং অ্যাডমিন যাচাইয়ের পর প্রকাশিত হবে।",
    }