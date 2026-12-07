"""AI Fashion Stylist — backend FastAPI.

Chạy:  uvicorn main:app --reload
Mở:    http://127.0.0.1:8000
"""
import json
import os
import random
import re
import shutil
import sqlite3
import uuid
from contextlib import closing
from typing import Optional

from agno.media import Image
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from fashion_agent import stylist_agent, vision_agent

DB_PATH = "tu_do_cua_toi.db"
UPLOAD_DIR = "images/wardrobe"
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}
CATEGORIES = ("top", "bottom", "shoes", "other")
OUTFIT_SLOTS = ("top", "bottom", "shoes")

app = FastAPI(title="AI Fashion Stylist")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# DATABASE
# ==========================================
def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with closing(get_conn()) as conn:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(wardrobe)")]
        if cols and "category" not in cols:
            # Bảng phiên bản cũ (không có ảnh, không có category) -> cất đi, không xoá
            conn.execute("ALTER TABLE wardrobe RENAME TO wardrobe_old")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS wardrobe (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                image_path  TEXT NOT NULL,
                name        TEXT,
                category    TEXT NOT NULL,
                item_type   TEXT,
                color       TEXT,
                style       TEXT,
                warmth      TEXT,
                created_at  TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()


def row_to_item(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["image_url"] = "/" + item["image_path"]
    return item


def insert_item(image_path: str, info: dict) -> dict:
    with closing(get_conn()) as conn:
        cur = conn.execute(
            """INSERT INTO wardrobe (image_path, name, category, item_type, color, style, warmth)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (image_path, info["name"], info["category"], info["type"],
             info["color"], info["style"], info["warmth"]),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM wardrobe WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_item(row)


init_db()


# ==========================================
# HELPERS
# ==========================================
def extract_json(text: str) -> dict:
    """Lấy object JSON đầu tiên trong câu trả lời của AI (bỏ ```json ... ``` nếu có)."""
    if not text:
        raise ValueError("AI không trả về nội dung")
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"AI không trả về JSON: {text[:200]}")
    data = json.loads(match.group(0))
    return {str(k).lower(): v for k, v in data.items()}


def run_agent_json(agent, prompt: str, **kwargs) -> dict:
    """Gọi agent và trả về JSON. agno không raise khi Gemini lỗi mà nhét lỗi vào
    content, nên phải tự kiểm tra để không lưu dữ liệu rác."""
    result = agent.run(prompt, **kwargs)
    print(f"\n🤖 [{agent.name}]\n{result.content}\n")
    if str(getattr(result, "status", "")).lower().endswith("error"):
        raise RuntimeError(str(result.content)[:300])
    data = extract_json(str(result.content))
    if "error" in data:
        err = data["error"]
        raise RuntimeError(err.get("message", err) if isinstance(err, dict) else err)
    return data


def analyze_image(path: str) -> dict:
    """Gọi AI Vision đọc 1 ảnh quần áo. Raise lỗi nếu AI không trả lời được."""
    prompt = """
    Analyze this clothing item and return ONLY a JSON object with exactly these keys:
    {
      "category": one of "top" | "bottom" | "shoes" | "other"
                  (top = shirts, t-shirts, sweaters, jackets, dresses; bottom = pants, jeans, skirts, shorts),
      "type":   short English item type, e.g. "t-shirt", "jeans", "sneakers",
      "color":  main color in English, e.g. "white", "navy blue",
      "style":  one of "casual", "formal", "sporty", "streetwear", "elegant", "vintage", "cute",
      "warmth": one of "light", "medium", "warm"  (how warm it is to wear),
      "name":   a short Vietnamese name for the item, e.g. "Áo len trắng viền đen"
    }
    """
    data = run_agent_json(vision_agent, prompt, images=[Image(filepath=path)])

    category = str(data.get("category", "")).lower().strip()
    if category not in CATEGORIES:
        category = "other"
    return {
        "category": category,
        "type": data.get("type") or "unknown",
        "color": data.get("color") or "unknown",
        "style": data.get("style") or "unknown",
        "warmth": data.get("warmth") or "medium",
        "name": data.get("name") or data.get("type") or "Món đồ",
    }


# ==========================================
# TÍNH NĂNG 1: TỦ ĐỒ (upload + AI đọc ảnh)
# ==========================================
@app.post("/api/wardrobe")
def add_clothes(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(400, "Chỉ nhận ảnh .png, .jpg, .jpeg, .webp")

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    image_path = f"{UPLOAD_DIR}/{uuid.uuid4().hex}{ext}"
    with open(image_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        info = analyze_image(image_path)
    except Exception as e:
        os.remove(image_path)  # AI lỗi -> không lưu món đồ rỗng vào tủ
        raise HTTPException(502, f"AI không đọc được ảnh: {e}")

    return insert_item(image_path, info)


@app.get("/api/wardrobe")
def list_wardrobe():
    with closing(get_conn()) as conn:
        rows = conn.execute("SELECT * FROM wardrobe ORDER BY category, id DESC").fetchall()
    return [row_to_item(r) for r in rows]


class ItemUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    color: Optional[str] = None
    style: Optional[str] = None


@app.patch("/api/wardrobe/{item_id}")
def update_item(item_id: int, data: ItemUpdate):
    changes = data.model_dump(exclude_none=True)
    if "category" in changes and changes["category"] not in CATEGORIES:
        raise HTTPException(400, f"category phải là một trong {CATEGORIES}")
    if not changes:
        raise HTTPException(400, "Không có gì để sửa")
    sets = ", ".join(f"{k} = ?" for k in changes)
    with closing(get_conn()) as conn:
        cur = conn.execute(f"UPDATE wardrobe SET {sets} WHERE id = ?", (*changes.values(), item_id))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(404, "Không tìm thấy món đồ")
        row = conn.execute("SELECT * FROM wardrobe WHERE id = ?", (item_id,)).fetchone()
    return row_to_item(row)


@app.delete("/api/wardrobe/{item_id}")
def delete_item(item_id: int):
    with closing(get_conn()) as conn:
        row = conn.execute("SELECT * FROM wardrobe WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy món đồ")
        conn.execute("DELETE FROM wardrobe WHERE id = ?", (item_id,))
        conn.commit()
    # Chỉ xoá file do người dùng upload, không đụng ảnh mẫu
    if row["image_path"].startswith(UPLOAD_DIR + "/") and os.path.exists(row["image_path"]):
        os.remove(row["image_path"])
    return {"deleted": item_id}


# ==========================================
# TÍNH NĂNG 2: GỢI Ý OUTFIT TỪ TỦ ĐỒ THẬT
# ==========================================
class OutfitRequest(BaseModel):
    mood: str
    weather: str
    event: str
    styles: list[str] = []
    temperature: Optional[float] = None  # °C, nếu lấy được thời tiết tự động
    avoid_ids: list[int] = []             # các món vừa gợi ý -> cố gắng đổi bộ khác


@app.post("/api/recommend")
def recommend_outfit(data: OutfitRequest):
    with closing(get_conn()) as conn:
        rows = conn.execute("SELECT * FROM wardrobe").fetchall()
    items = [row_to_item(r) for r in rows]

    by_cat = {slot: [i for i in items if i["category"] == slot] for slot in OUTFIT_SLOTS}
    missing = [slot for slot, lst in by_cat.items() if not lst]
    if missing:
        names = {"top": "áo", "bottom": "quần/váy", "shoes": "giày"}
        raise HTTPException(
            400, "Tủ đồ chưa có " + ", ".join(names[m] for m in missing) + ". Hãy upload thêm nhé!"
        )

    wardrobe_for_ai = {
        slot: [
            {k: i[k] for k in ("id", "name", "item_type", "color", "style", "warmth")}
            for i in lst
        ]
        for slot, lst in by_cat.items()
    }
    temp_line = f"- Temperature: {data.temperature:.0f}°C\n" if data.temperature is not None else ""
    avoid_line = (
        f"- The user just saw items {data.avoid_ids}; pick a DIFFERENT combination if possible.\n"
        if data.avoid_ids else ""
    )

    prompt = f"""
Context:
- Mood: {data.mood}
- Weather: {data.weather}
{temp_line}- Event: {data.event}
- Preferred styles: {", ".join(data.styles) or "any"}
{avoid_line}
The user's wardrobe (choose ONLY from these ids):
{json.dumps(wardrobe_for_ai, ensure_ascii=False, indent=2)}

Return ONLY this JSON:
{{"top_id": <id>, "bottom_id": <id>, "shoes_id": <id>, "reason": "<Vietnamese explanation>"}}
"""
    try:
        ai = run_agent_json(stylist_agent, prompt)
    except Exception as e:
        raise HTTPException(502, f"Lỗi khi gọi AI: {e}")

    # Kiểm tra AI có chọn đúng id trong tủ đồ không; nếu bịa id thì chọn thay
    outfit, fixed = {}, []
    for slot in OUTFIT_SLOTS:
        valid = {i["id"]: i for i in by_cat[slot]}
        try:
            chosen = valid.get(int(ai.get(f"{slot}_id")))
        except (TypeError, ValueError):
            chosen = None
        if chosen is None:
            chosen = random.choice(by_cat[slot])
            fixed.append(slot)
        outfit[slot] = chosen

    reason = ai.get("reason") or "Bộ này hợp với hôm nay của bạn!"
    if fixed:
        print(f"⚠️  AI chọn id không hợp lệ cho {fixed}, đã chọn thay ngẫu nhiên.")

    return {"outfit": outfit, "reason": reason}


# ==========================================
# FRONTEND (mount cuối cùng để không che các route /api)
# ==========================================
app.mount("/images", StaticFiles(directory="images"), name="images")
app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
