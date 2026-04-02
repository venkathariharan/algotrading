"""Shared email utility for order notifications."""
import configparser
import os
from typing import Optional


def send_email(to_addr: str, subject: str, body: str, html_body: Optional[str] = None) -> Optional[str]:
    """Send email via SMTP. Returns None on success, error message on failure.
    If html_body is provided, sends multipart (plain + HTML) so clients show formatted content."""
    config = configparser.ConfigParser()
    config_path = os.path.join(os.path.dirname(__file__), "config.ini")
    if not os.path.exists(config_path):
        return "config.ini not found. Add [EMAIL] section with SMTP settings."
    config.read(config_path)
    try:
        host = config.get("EMAIL", "SMTP_HOST", fallback="")
        port = int(config.get("EMAIL", "SMTP_PORT", fallback="587"))
        user = config.get("EMAIL", "SMTP_USER", fallback="")
        password = config.get("EMAIL", "SMTP_PASSWORD", fallback="")
        from_addr = config.get("EMAIL", "FROM_ADDR", fallback=user)
        if not host or not user or not password:
            return "Email not configured. Add [EMAIL] section with SMTP_HOST, SMTP_USER, SMTP_PASSWORD."
    except Exception as e:
        return f"Email config error: {e}"

    try:
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = from_addr
        msg["To"] = to_addr
        msg.attach(MIMEText(body, "plain"))
        if html_body:
            msg.attach(MIMEText(html_body, "html"))
        with smtplib.SMTP(host, port) as server:
            server.starttls()
            server.login(user, password)
            server.sendmail(from_addr, [to_addr], msg.as_string())
        return None
    except Exception as e:
        return str(e)


def get_notify_email() -> Optional[str]:
    """Get notification email from config (NOTIFY_EMAIL). Returns None if not set."""
    config = configparser.ConfigParser()
    config_path = os.path.join(os.path.dirname(__file__), "config.ini")
    if not os.path.exists(config_path):
        return None
    config.read(config_path)
    return config.get("EMAIL", "NOTIFY_EMAIL", fallback="").strip() or None
