"""Notification Service - dich vu gui mail (port 3005, stateless).

Nhan POST /internal/notify tu cac service khac, gui mail qua SMTP.
Chua set SMTP_USER / SMTP_PASS thi in ra console dang [DEV MAIL]
(pattern giong otp-service giua ky) va tra sent=false — KHONG fail
request, de khong lam hong luong chinh (tao don / thanh toan / giao hang).
"""

import hmac
import os
import smtplib
from email.message import EmailMessage

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, EmailStr, Field

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
MAIL_FROM = os.getenv("MAIL_FROM", SMTP_USER or "noreply@food-order.local")
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY") or None

app = FastAPI(title="Notification Service")
Instrumentator().instrument(app).expose(app)


@app.exception_handler(HTTPException)
async def http_exc_handler(_req, exc: HTTPException):
    body = exc.detail if isinstance(exc.detail, dict) else {"code": "ERROR", "message": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exc_handler(_req, exc: RequestValidationError):
    errors = exc.errors()
    message = errors[0]["msg"] if errors else "Du lieu khong hop le"
    return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR", "message": message})


def loi(status: int, code: str, message: str):
    raise HTTPException(status, {"code": code, "message": message})


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    if INTERNAL_API_KEY and not (
        x_internal_key and hmac.compare_digest(x_internal_key, INTERNAL_API_KEY)
    ):
        loi(401, "UNAUTHORIZED", "Internal key khong hop le")


def _gui_mail(to_email: str, subject: str, body: str) -> tuple[bool, str]:
    """Tra (sent, channel). Loi SMTP cung khong raise — tra sent=false."""
    if not SMTP_USER or not SMTP_PASS:
        # Che do dev: chi in ra console, giong [DEV MAIL] cua otp-service.
        print(f"[DEV MAIL] to={to_email} | {subject}\n{body}")
        return False, "console"
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = MAIL_FROM, to_email, subject
        msg.set_content(body)
        if SMTP_PORT == 465:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as s:
                s.login(SMTP_USER, SMTP_PASS)
                s.send_message(msg)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
                s.starttls()
                s.login(SMTP_USER, SMTP_PASS)
                s.send_message(msg)
        return True, "smtp"
    except Exception as e:
        print(f"[Mail] loi gui mail toi {to_email}: {e}")
        return False, "smtp"


class NotifyReq(BaseModel):
    to_email: EmailStr = Field(..., alias="toEmail")
    subject: str = Field(..., min_length=1, max_length=255)
    body: str = Field(..., min_length=1)

    model_config = {"populate_by_name": True}


@app.get("/health")
def health():
    return {"status": "ok", "channel": "smtp" if (SMTP_USER and SMTP_PASS) else "console"}


@app.post("/internal/notify", dependencies=[Depends(require_internal_key)])
def notify(req: NotifyReq):
    """Gui mail. Luon tra 200, gui that hay khong xem field sent."""
    sent, channel = _gui_mail(str(req.to_email), req.subject, req.body)
    return {"sent": sent, "channel": channel}
