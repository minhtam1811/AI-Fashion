# 👗 AI Fashion Stylist

AI gợi ý trang phục dựa trên **cảm xúc, thời tiết và sự kiện**, chọn từ **chính tủ đồ của bạn**.

## Cách hoạt động

1. **Upload quần áo** → Gemini Vision đọc ảnh, tự phân loại (áo / quần-váy / giày), màu, phong cách, độ ấm → lưu vào SQLite.
2. **Chọn ngữ cảnh** → thời tiết (chọn tay hoặc tự lấy theo vị trí qua Open-Meteo), cảm xúc, sự kiện, style yêu thích.
3. **AI Stylist** nhận danh sách đồ trong tủ, chọn 1 áo + 1 quần + 1 giày theo `id` và giải thích lý do. Server kiểm tra lại id để AI không "bịa" ra món đồ không có.

## Cài đặt & chạy

```bash
pip install -r requirements.txt
cp .env.example .env        # rồi điền GOOGLE_API_KEY
python seed_samples.py      # (tuỳ chọn) nạp ảnh mẫu trong images/tops|bottoms|shoes
uvicorn main:app --reload
```

Mở http://127.0.0.1:8000

## Cấu trúc

| Đường dẫn | Vai trò |
|---|---|
| `main.py` | FastAPI: API tủ đồ + gợi ý, phục vụ frontend |
| `fashion_agent.py` | 2 agent Gemini (stylist, vision), đọc key từ `.env` |
| `seed_samples.py` | Nạp ảnh mẫu vào tủ đồ |
| `frontend/` | Giao diện HTML (login → chọn style → ngữ cảnh → kết quả, upload, tủ đồ) |
| `images/wardrobe/` | Ảnh người dùng upload (không commit) |

## API

| Method | Path | Mô tả |
|---|---|---|
| `POST` | `/api/wardrobe` | Upload 1 ảnh (form field `file`) |
| `GET` | `/api/wardrobe` | Danh sách đồ |
| `PATCH` | `/api/wardrobe/{id}` | Sửa `name`, `category`, `color`, `style` |
| `DELETE` | `/api/wardrobe/{id}` | Xoá món đồ |
| `POST` | `/api/recommend` | `{mood, weather, event, styles, temperature?, avoid_ids?}` |

## Hướng phát triển

- Đăng nhập thật (hiện `login.html` chỉ là giao diện) và tủ đồ riêng cho từng người.
- Lưu lịch sử outfit đã mặc để tránh lặp lại, cho phép chấm điểm 👍/👎.
- Thêm phụ kiện / áo khoác cho ngày lạnh.
