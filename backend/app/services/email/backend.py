import abc
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional, List, Dict, Any

from app.core.config import settings

logger = logging.getLogger("enterprise_document_intelligence.email")


class BaseEmailBackend(abc.ABC):
    @abc.abstractmethod
    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        """Sends an email message to the recipient."""
        pass


class MockEmailBackend(BaseEmailBackend):
    """
    Test and development email backend that captures all dispatched messages in-memory.
    Never initiates actual socket connections or sends real emails.
    """
    _sent_messages: List[Dict[str, Any]] = []

    def __init__(self):
        pass

    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        message_record = {
            "to_email": to_email,
            "subject": subject,
            "body": body,
            "html_body": html_body,
        }
        self._sent_messages.append(message_record)
        logger.info(f"[MockEmailBackend] Captured email to '{to_email}' with subject '{subject}'.")
        return True

    @classmethod
    def get_sent_messages(cls) -> List[Dict[str, Any]]:
        return list(cls._sent_messages)

    @classmethod
    def clear(cls) -> None:
        cls._sent_messages.clear()


class SMTPEmailBackend(BaseEmailBackend):
    """
    Production SMTP email backend with strict credential protection and environment configuration.
    """
    def send_email(
        self,
        to_email: str,
        subject: str,
        body: str,
        html_body: Optional[str] = None,
    ) -> bool:
        if not settings.SMTP_SERVER or not settings.ALERT_SENDER_EMAIL:
            logger.warning("SMTP server or sender email not configured. Suppressing email delivery.")
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.ALERT_SENDER_EMAIL
            msg["To"] = to_email

            part1 = MIMEText(body, "plain")
            msg.attach(part1)

            if html_body:
                part2 = MIMEText(html_body, "html")
                msg.attach(part2)

            with smtplib.SMTP(settings.SMTP_SERVER, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.ALERT_SENDER_EMAIL, [to_email], msg.as_string())

            logger.info(f"Successfully dispatched email alert to recipient.")
            return True
        except Exception as exc:
            # Note: Do not log credentials or sensitive connection payload
            logger.error(f"Failed to dispatch email via SMTP server: {type(exc).__name__}")
            return False


class EmailService:
    """
    Central email dispatching service managing backend selection and notification formatting.
    """
    def __init__(self, backend: Optional[BaseEmailBackend] = None):
        if backend:
            self.backend = backend
        elif settings.TESTING or not settings.ENABLE_EMAIL_ALERTS:
            self.backend = MockEmailBackend()
        else:
            self.backend = SMTPEmailBackend()

    def send_deadline_alert(
        self,
        to_email: str,
        title: str,
        document_title: str,
        deadline_date: str,
        days_remaining: int,
        document_url: str,
    ) -> bool:
        subject = f"[Action Required] {title} - {document_title}"
        if days_remaining < 0:
            urgency_msg = f"This item is OVERDUE by {abs(days_remaining)} day(s)!"
        elif days_remaining == 0:
            urgency_msg = "This item is DUE TODAY!"
        else:
            urgency_msg = f"Due date in {days_remaining} day(s) on {deadline_date}."

        body = (
            f"Enterprise Document Intelligence - Deadline Alert\n\n"
            f"{title}\n"
            f"Document: {document_title}\n"
            f"Status: {urgency_msg}\n"
            f"Deadline Date: {deadline_date}\n\n"
            f"Review document online at: {document_url}\n"
        )
        return self.backend.send_email(to_email=to_email, subject=subject, body=body)


# Global singleton instance
email_service = EmailService()
