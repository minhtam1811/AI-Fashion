"""Khởi tạo các AI agent (Gemini qua thư viện agno).

API key được đọc từ file .env (biến GOOGLE_API_KEY) — KHÔNG ghi key vào code.
"""
import os
import sys

from agno.agent import Agent
from agno.models.google import Gemini
from dotenv import load_dotenv

load_dotenv()
sys.stdout.reconfigure(encoding="utf-8")

API_KEY = os.getenv("GOOGLE_API_KEY")
MODEL_ID = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not API_KEY:
    raise RuntimeError(
        "Thiếu GOOGLE_API_KEY. Hãy copy .env.example thành .env và điền key của bạn."
    )


def _model() -> Gemini:
    return Gemini(id=MODEL_ID, api_key=API_KEY)


# Agent 1: chọn outfit từ tủ đồ có sẵn của người dùng
stylist_agent = Agent(
    name="Fashion Stylist AI",
    model=_model(),
    instructions="""
You are a professional personal stylist.
You ONLY choose clothes from the user's own wardrobe list that you are given (by id).
Consider the weather (and temperature if given), the user's mood, the event, and their preferred styles.
Color harmony matters: make the top, bottom and shoes work together.
Always reply with a single valid JSON object and nothing else.
Write the "reason" field in Vietnamese, 2-3 friendly sentences.
""",
)

# Agent 2: đọc ảnh quần áo và trích xuất thuộc tính
vision_agent = Agent(
    name="Clothes Vision AI",
    model=_model(),
    instructions="""
You analyze a photo of a single clothing item.
Always reply with a single valid JSON object and nothing else.
""",
)
