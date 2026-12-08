"""Sends plain-text email through the SMTP account set in .env."""
import smtplib
import ssl
from email.message import EmailMessage

from . import config as C


def smtp_ready() -> bool:
    return bool(C.SMTP_HOST and C.SMTP_FROM)


def mode() -> str:
    """off | smtp | dev  - how verification codes are delivered."""
    if C.EMAIL_VERIFY == "off":
        return "off"
    if C.EMAIL_VERIFY == "dev":
        return "dev"
    return "smtp" if smtp_ready() else ("off" if C.EMAIL_VERIFY == "auto" else "smtp")


def send(to: str, subject: str, body: str):
    if mode() == "dev":
        print(f"\n[BOSES dev mail] to={to} subject={subject}\n{body}\n", flush=True)
        return
    if not smtp_ready():
        raise RuntimeError("Email is not set up on this server (BOSES_SMTP_HOST is empty).")
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"BOSES <{C.SMTP_FROM}>", to, subject
    m.set_content(body)
    ctx = ssl.create_default_context()
    if C.SMTP_SECURITY == "ssl":
        s = smtplib.SMTP_SSL(C.SMTP_HOST, C.SMTP_PORT, timeout=20, context=ctx)
    else:
        s = smtplib.SMTP(C.SMTP_HOST, C.SMTP_PORT, timeout=20)
        if C.SMTP_SECURITY == "starttls":
            s.starttls(context=ctx)
    try:
        if C.SMTP_USER:
            s.login(C.SMTP_USER, C.SMTP_PASSWORD)
        s.send_message(m)
    finally:
        try:
            s.quit()
        except Exception:
            pass
