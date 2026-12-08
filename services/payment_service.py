import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional


@dataclass
class PaymentRecord:
    order_id: str
    mess_id: str
    amount: float
    method: str               # "COD", "BKASH", "NAGAD"
    status: str               # "PENDING_COD", "PAID", "FAILED"
    transaction_id: Optional[str] = None
    verified_at: Optional[str] = None


class PaymentService:
    """
    বাকিতে অর্ডার নিয়ন্ত্রণ (Cash-Only Protection) এবং
    বিকাশ/নগদ ওয়েবহুক পেমেন্ট ভেরিফিকেশন পরিচালনা করে।
    """

    def __init__(self, webhook_secret: str, min_paid_orders_for_credit: int = 15):
        self.webhook_secret = (webhook_secret or "").encode("utf-8")
        self.min_paid_orders_for_credit = min_paid_orders_for_credit

    def validate_payment_method(
        self,
        requested_method: str,
        completed_paid_orders: int,
        is_admin_whitelisted: bool = False,
    ) -> Dict[str, Any]:
        """নতুন মেস বাকিতে অর্ডার করতে চাইলে তা স্বয়ংক্রিয়ভাবে বাতিল করে।"""
        method = (requested_method or "").strip().upper()

        if method in {"COD", "BKASH", "NAGAD"}:
            return {"allowed": True, "method": method, "message": "পেমেন্ট পদ্ধতি অনুমোদিত।"}

        if method == "CREDIT":
            if is_admin_whitelisted and completed_paid_orders >= self.min_paid_orders_for_credit:
                return {"allowed": True, "method": "CREDIT", "message": "অনুমোদিত নিয়মিত মেস (বাকি প্রযোজ্য)।"}
            return {
                "allowed": False,
                "method": method,
                "message": "দুঃখিত, আমাদের কম দামে তাজা সবজি সরবরাহ চালু রাখতে কেবল ক্যাশ অন ডেলিভারি (COD) বা বিকাশ/নগদ গ্রহণ করা হয়।",
            }

        return {"allowed": False, "method": method, "message": "অগ্রহণযোগ্য পেমেন্ট মাধ্যম।"}

    def verify_webhook_signature(self, raw_payload: bytes, received_signature: str) -> bool:
        """বাইরের কেউ ভুয়া পেমেন্ট মেসেজ পাঠাচ্ছে কি না তা HMAC দিয়ে যাচাই করে।"""
        if not self.webhook_secret or not received_signature or not received_signature.strip():
            return False

        expected_signature = hmac.new(
            self.webhook_secret,
            raw_payload,
            hashlib.sha256,
        ).hexdigest()

        return hmac.compare_digest(
            expected_signature.encode("utf-8"),
            received_signature.strip().encode("utf-8"),
        )

    def process_mobile_payment(
        self,
        order_id: str,
        mess_id: str,
        expected_amount: float,
        paid_amount: float,
        method: str,
        transaction_id: str,
    ) -> PaymentRecord:
        """বিকাশ বা নগদে পাঠানো টাকার পরিমাণ এবং অর্ডার বিল মিলিয়ে স্ট্যাটাস আপডেট করে।"""
        clean_method = (method or "").strip().upper()
        if clean_method not in {"BKASH", "NAGAD"}:
            raise ValueError("শুধুমাত্র BKASH বা NAGAD সমর্থিত।")

        clean_trx = (transaction_id or "").strip()
        if not clean_trx or round(paid_amount, 2) < round(expected_amount, 2):
            return PaymentRecord(
                order_id=order_id,
                mess_id=mess_id,
                amount=paid_amount,
                method=clean_method,
                status="FAILED",
                transaction_id=clean_trx or None,
            )

        return PaymentRecord(
            order_id=order_id,
            mess_id=mess_id,
            amount=paid_amount,
            method=clean_method,
            status="PAID",
            transaction_id=clean_trx,
            verified_at=datetime.now(timezone.utc).isoformat(),
        )