"""Nạp các ảnh mẫu trong images/tops, images/bottoms, images/shoes vào tủ đồ.

    python seed_samples.py          # dùng AI đọc màu/kiểu từng ảnh
    python seed_samples.py --no-ai  # chỉ nạp theo thư mục, không gọi AI

Ảnh nào đã có trong tủ đồ thì bỏ qua, nên chạy lại nhiều lần không bị trùng.
"""
import os
import sys
import time
from contextlib import closing

from main import ALLOWED_EXT, analyze_image, get_conn, insert_item

FOLDERS = {"images/tops": "top", "images/bottoms": "bottom", "images/shoes": "shoes"}
use_ai = "--no-ai" not in sys.argv

with closing(get_conn()) as conn:
    existing = {r["image_path"] for r in conn.execute("SELECT image_path FROM wardrobe")}

added = 0
for folder, category in FOLDERS.items():
    if not os.path.isdir(folder):
        continue
    for fname in sorted(os.listdir(folder)):
        path = f"{folder}/{fname}"
        if os.path.splitext(fname)[1].lower() not in ALLOWED_EXT or path in existing:
            continue
        info = {"type": category, "color": "unknown", "style": "unknown",
                "warmth": "medium", "name": os.path.splitext(fname)[0]}
        if use_ai:
            for attempt in range(3):
                try:
                    info.update(analyze_image(path))
                    break
                except Exception as e:
                    print(f"  ⚠️  AI lỗi với {path} (lần {attempt + 1}): {str(e)[:120]}")
                    time.sleep(20)  # gói Gemini miễn phí hay bị 429 khi gọi dồn dập
            else:
                print(f"  ⏭️  Bỏ qua {path}, chạy lại script sau để thử tiếp.")
                continue
        info["category"] = category  # thư mục là nguồn đúng nhất cho category
        insert_item(path, info)
        added += 1
        print(f"✅ {path} -> {info['name']} ({info['color']}, {info['style']})")

print(f"\nĐã thêm {added} món vào tủ đồ.")
