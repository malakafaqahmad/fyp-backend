import imaplib
import email
from email.header import decode_header
from config import settings
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def fetch_emails(limit: int = 5):
    """
    Real fetcher for Gmail using IMAP.
    Requires GMAIL_USER and GMAIL_APP_PASSWORD in settings.
    """
    if not settings.GMAIL_USER or not settings.GMAIL_APP_PASSWORD:
        logger.warning("GMAIL_USER or GMAIL_APP_PASSWORD not set. Falling back to mock data.")
        return await _fetch_mock_emails(limit)

    try:
        # Connect to Gmail IMAP
        mail = imaplib.IMAP4_SSL("imap.gmail.com")
        mail.login(settings.GMAIL_USER, settings.GMAIL_APP_PASSWORD)
        mail.select("inbox")

        # Search for all emails
        status, messages = mail.search(None, "ALL")
        if status != "OK":
            raise Exception("Failed to search emails")

        # Get the list of email IDs
        email_ids = messages[0].split()
        # Take the last 'limit' emails
        latest_email_ids = email_ids[-limit:]
        latest_email_ids.reverse()

        results = []
        for e_id in latest_email_ids:
            # Fetch the email data
            res, msg_data = mail.fetch(e_id, "(RFC822)")
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    # Decode subject
                    subject, encoding = decode_header(msg["Subject"])[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding if encoding else "utf-8")
                    
                    # Decode From
                    from_, encoding = decode_header(msg.get("From"))[0]
                    if isinstance(from_, bytes):
                        from_ = from_.decode(encoding if encoding else "utf-8")
                    
                    # Get body
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            content_disposition = str(part.get("Content-Disposition"))
                            if content_type == "text/plain" and "attachment" not in content_disposition:
                                body = part.get_payload(decode=True).decode()
                                break
                    else:
                        body = msg.get_payload(decode=True).decode()

                    results.append({
                        "id": e_id.decode(),
                        "from": from_,
                        "subject": subject,
                        "date": msg.get("Date"),
                        "body": body[:2000] # Limit body length for RAG
                    })
        
        mail.logout()
        return results

    except Exception as e:
        logger.error(f"Error fetching real emails: {e}")
        return await _fetch_mock_emails(limit)

async def _fetch_mock_emails(limit: int):
    # Original mock data as fallback
    mock_emails = [
        {
            "id": "msg-001",
            "from": "john.doe@example.com",
            "subject": "Project Update: FYP milestones",
            "date": "2026-04-18 10:00 AM",
            "body": "Hi there, I wanted to confirm that the RAG implementation is on track. We need to focus on Zoom/Gmail integrations next."
        },
        {
            "id": "msg-002",
            "from": "university@edu.com",
            "subject": "FYP Presentation Schedule",
            "date": "2026-04-19 09:15 AM",
            "body": "The final presentations for the FYP are scheduled for May 15th. Please ensure all documentation is complete."
        }
    ]
    return mock_emails[:limit]

def format_email_for_ingestion(email: dict) -> str:
    """Formats an email dict into a searchable text block."""
    return f"""
SOURCE: GMAIL (IMAP)
FROM: {email['from']}
SUBJECT: {email['subject']}
DATE: {email['date']}
CONTENT:
{email['body']}
    """.strip()
