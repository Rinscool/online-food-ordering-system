# Notification Service (port 3005, stateless)

Dịch vụ gửi mail: các service khác gọi POST /internal/notify để gửi mail
cho khách (đơn tạo xong, thanh toán xong, giao xong). Service này không
có database.

## Chạy local

```bash
pip install -r requirements.txt
uvicorn main:app --port 3005
```

## Env

| Biến | Mặc định | Ghi chú |
|---|---|---|
| INTERNAL_API_KEY | (trống) | Key nội bộ, phải trùng các service khác |
| SMTP_HOST | smtp.gmail.com | |
| SMTP_PORT | 587 | 465 → SSL, còn lại → STARTTLS |
| SMTP_USER / SMTP_PASS | (trống) | SMTP_PASS là app password (Gmail) |
| MAIL_FROM | SMTP_USER hoặc noreply@food-order.local | |

## Endpoints

| Method | Path | Ghi chú |
|---|---|---|
| POST | /internal/notify | x-internal-key; body {to_email, subject, body} → 200 {sent, channel}; **luôn trả 200, lỗi cũng không fail request** |
| GET | /health, /metrics | |

## Lưu ý

- Chưa set SMTP_USER/SMTP_PASS → in mail ra console dạng `[DEV MAIL]`
  (giống pattern OTP giữa kỳ), trả `{sent: false, channel: "console"}`.
- SMTP lỗi (sai pass, mất mạng...) → log lỗi, trả
  `{sent: false, channel: "smtp"}`, vẫn 200 để không làm hỏng luồng chính.
- Không có `db/init.sql` vì service stateless, đúng mục 9 hợp đồng.

## Chạy test

```bash
pip install pytest
python -m pytest tests -q
```

## Ghi chú
- Dockerfile chạy user không phải root và bật `PYTHONUNBUFFERED` để dòng `[DEV MAIL]` hiện ngay trong `docker compose logs`.
