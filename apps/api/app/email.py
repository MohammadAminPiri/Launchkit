import smtplib
from email.message import EmailMessage

from app.config import settings


def send(to: str, subject: str, body: str) -> None:
    """Send a plain-text email over SMTP. Endpoints schedule this with BackgroundTasks
    (`background.add_task(email.send, ...)`) so the response does not wait for SMTP.

    shortcut: a failed send is only logged by the server, there is no retry; move to
    a job queue when email delivery must be guaranteed."""
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
