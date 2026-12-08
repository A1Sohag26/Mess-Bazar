import asyncio
import json
import traceback
from collections import defaultdict
from typing import Dict, List

from google import genai
from google.genai import types
from openai import OpenAI

from ai_engine.prompts import get_system_prompt
from ai_engine.tools import (
    calculate_order_bill,
    format_prices_for_prompt,
    place_mess_order,
    report_customer_complaint,
)
from config.settings import settings

GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
]


class MessBazarAIEngine:
    def __init__(self):
        self.gemini_key = settings.GEMINI_API_KEY
        self.openai_key = settings.OPENAI_API_KEY

        self.gemini_client = genai.Client(api_key=self.gemini_key) if self.gemini_key else None
        self.openai_client = OpenAI(api_key=self.openai_key) if self.openai_key else None

    def _run_with_gemini(self, user_message: str, chat_history: List[Dict[str, str]]) -> str:
        """প্রাইমারি ইঞ্জিন: Google Gemini"""
        if not self.gemini_client:
            raise RuntimeError("GEMINI_API_KEY সেট করা নেই। অনুগ্রহ করে .env ফাইল পরীক্ষা করুন।")

        system_instruction = get_system_prompt(format_prices_for_prompt())

        contents = []
        for msg in chat_history[-10:]:
            role = "user" if msg["role"] == "user" else "model"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=msg["content"])]))

        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[calculate_order_bill, place_mess_order, report_customer_complaint],
            temperature=0.3,
        )

        last_err = None
        for model_name in GEMINI_MODELS:
            try:
                response = self.gemini_client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                if response.text:
                    return response.text
            except Exception as err:
                last_err = err
                if "NOT_FOUND" in str(err) or "404" in str(err):
                    continue
                raise

        raise RuntimeError(f"কোনো Gemini মডেল সাড়া দেয়নি: {last_err}")

    def _run_with_openai_fallback(self, user_message: str, chat_history: List[Dict[str, str]]) -> str:
        """ব্যাকআপ ইঞ্জিন: Gemini ব্যর্থ হলে OpenAI ব্যবহার করবে"""
        if not self.openai_client:
            raise RuntimeError("OPENAI_API_KEY সেট করা নেই।")

        system_instruction = get_system_prompt(format_prices_for_prompt())
        messages = [{"role": "system", "content": system_instruction}]

        for msg in chat_history[-10:]:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": user_message})

        tools_schema = [
            {
                "type": "function",
                "function": {
                    "name": "calculate_order_bill",
                    "description": "পণ্যের তালিকা ও পরিমাণ অনুযায়ী নির্ভুল বিল হিসাব করে।",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "quantity": {"type": "number"},
                                    },
                                    "required": ["name", "quantity"],
                                },
                            }
                        },
                        "required": ["items"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "place_mess_order",
                    "description": "মেস বা স্টুডেন্টের নাম, এলাকা, মোবাইল নম্বর ও পণ্যের তালিকা দিয়ে অর্ডার কনফার্ম করে।",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "mess_name": {"type": "string"},
                            "area": {"type": "string"},
                            "phone": {"type": "string"},
                            "items": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "name": {"type": "string"},
                                        "quantity": {"type": "number"},
                                    },
                                    "required": ["name", "quantity"],
                                },
                            },
                            "notes": {"type": "string"},
                        },
                        "required": ["mess_name", "area", "phone", "items"],
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "report_customer_complaint",
                    "description": "পণ্যের মান, ডেলিভারি বা অর্ডার সংক্রান্ত কাস্টমারের অভিযোগ সেভ করে এবং অ্যাডমিনের Gmail-এ পাঠায়।",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "mess_name": {"type": "string"},
                            "area": {"type": "string"},
                            "phone": {"type": "string"},
                            "complaint_text": {"type": "string"},
                            "order_pin": {"type": "string"},
                        },
                        "required": ["mess_name", "area", "phone", "complaint_text"],
                    },
                },
            },
        ]

        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            tools=tools_schema,
            temperature=0.3,
        )

        msg = response.choices[0].message
        if msg.tool_calls:
            messages.append(msg)
            for tool_call in msg.tool_calls:
                args = json.loads(tool_call.function.arguments)
                if tool_call.function.name == "calculate_order_bill":
                    tool_result = calculate_order_bill(**args)
                elif tool_call.function.name == "place_mess_order":
                    tool_result = place_mess_order(**args)
                elif tool_call.function.name == "report_customer_complaint":
                    tool_result = report_customer_complaint(**args)
                else:
                    tool_result = json.dumps({"error": "Unknown tool"})

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                })

            final_response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                temperature=0.3,
            )
            return final_response.choices[0].message.content

        return msg.content

    def generate_reply(self, user_message: str, chat_history: List[Dict[str, str]] = None) -> str:
        if chat_history is None:
            chat_history = []

        try:
            return self._run_with_gemini(user_message, chat_history)
        except Exception as gemini_err:
            print(f"[Warning] Gemini failed: {gemini_err}")
            traceback.print_exc()
            try:
                return self._run_with_openai_fallback(user_message, chat_history)
            except Exception as openai_err:
                print(f"[Error] Fallback also failed: {openai_err}")
                return "দুঃখিত, এই মুহূর্তে AI সার্ভারে সাময়িক সংযোগ সমস্যা হচ্ছে। অনুগ্রহ করে ১ মিনিট পর আবার চেষ্টা করুন।"


_ai_engine = MessBazarAIEngine()
_SESSION_HISTORIES: Dict[str, List[Dict[str, str]]] = defaultdict(list)
_SESSION_GENERATIONS: Dict[str, int] = defaultdict(int)


async def process_mess_chat(
    session_id: str,
    mess_name: str,
    zone: str,
    user_message: str,
    delivery_slot: str,
    edit_turn_index: int | None = None,
) -> str:
    """routes_chat.py থেকে কল হওয়া মূল ফাংশন"""
    _SESSION_GENERATIONS[session_id] += 1
    current_gen = _SESSION_GENERATIONS[session_id]

    if edit_turn_index is not None and edit_turn_index >= 0:
        _SESSION_HISTORIES[session_id] = _SESSION_HISTORIES[session_id][: edit_turn_index * 2]

    history = _SESSION_HISTORIES[session_id]
    contextual_prompt = (
        f"[কাস্টমার তথ্য — মেস বা স্টুডেন্টের নাম: {mess_name}, এলাকা ও ঠিকানা: {zone}, মোবাইল: {session_id}, "
        f"ডেলিভারি স্লট: {delivery_slot}]\nমেসেজ: {user_message}"
    )

    reply = await asyncio.to_thread(_ai_engine.generate_reply, contextual_prompt, history)

    if _SESSION_GENERATIONS[session_id] == current_gen:
        history.append({"role": "user", "content": contextual_prompt})
        history.append({"role": "assistant", "content": reply})
        if len(history) > 20:
            _SESSION_HISTORIES[session_id] = history[-20:]

    return reply