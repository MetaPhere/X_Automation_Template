"""
email_notifier.py - Send confirmation/failure emails when tweets are published.

Transport: Gmail SMTP (smtp.gmail.com:587, STARTTLS).
Requires a Gmail App Password (not your login password).

This module is NON-FATAL: failures are logged as warnings and the calling
code (main.py) continues — the tweet is already posted.
"""

import logging
import smtplib
from datetime import datetime, timezone, timedelta
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

GMAIL_SMTP_HOST = "smtp.gmail.com"
GMAIL_SMTP_PORT = 587


def _build_html_body(
    topic: str,
    topic_source: str,
    tweet_text: str,
    tweet_url: str,
    tweet_id: str,
    timestamp: str,
    has_image: bool,
    handle: str,
    handle_name: str,
) -> str:
    image_section = ""
    if has_image:
        image_section = """
        <tr>
          <td style="padding: 16px 0 0 0;">
            <p style="margin: 0 0 8px 0; color: #8A9BB0; font-size: 13px; text-transform: uppercase; letter-spacing: 1px;">INFOGRAPHIC</p>
            <img src="cid:infographic" alt="Infographic" style="width:100%; max-width:600px; border-radius:8px; border:1px solid #1E3A5F;" />
          </td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="margin:0; padding:0; background-color:#0A1628; font-family: -apple-system, 'Segoe UI', Arial, sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
    <tr>
      <td align="center" style="padding: 32px 16px;">
        <table role="presentation" width="100%" style="max-width:620px; background:#0D1B2A; border-radius:12px; overflow:hidden; border:1px solid #1E3A5F;">
          <tr>
            <td style="background: linear-gradient(135deg, #0D1B2A 0%, #1E3A5F 100%); padding: 28px 32px; border-bottom: 2px solid #C9A227;">
              <p style="margin:0; color:#C9A227; font-size:13px; text-transform:uppercase; letter-spacing:2px; font-weight:600;">{handle}</p>
              <h1 style="margin:8px 0 0 0; color:#FFFFFF; font-size:22px; font-weight:700;">Tweet Published</h1>
              <p style="margin:6px 0 0 0; color:#8A9BB0; font-size:13px;">{timestamp}</p>
            </td>
          </tr>
          <tr>
            <td style="padding: 28px 32px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td style="padding-bottom: 20px;">
                    <p style="margin:0 0 6px 0; color:#8A9BB0; font-size:12px; text-transform:uppercase; letter-spacing:1px;">TOPIC SOURCE</p>
                    <p style="margin:0; color:#C9A227; font-size:15px; font-weight:600;">{topic_source}</p>
                    <p style="margin:4px 0 0 0; color:#FFFFFF; font-size:15px;">{topic}</p>
                  </td>
                </tr>
                <tr><td style="border-top:1px solid #1E3A5F; padding-bottom:20px;"></td></tr>
                <tr>
                  <td style="padding-bottom: 20px;">
                    <p style="margin:0 0 10px 0; color:#8A9BB0; font-size:12px; text-transform:uppercase; letter-spacing:1px;">TWEET CONTENT</p>
                    <div style="background:#0A1628; border-left:3px solid #C9A227; border-radius:4px; padding:16px 18px;">
                      <p style="margin:0; color:#FFFFFF; font-size:16px; line-height:1.6; white-space:pre-wrap;">{tweet_text}</p>
                    </div>
                    <p style="margin:8px 0 0 0; color:#8A9BB0; font-size:12px;">{len(tweet_text)} / 280 characters</p>
                  </td>
                </tr>
                <tr>
                  <td style="padding-bottom: 24px;">
                    <a href="{tweet_url}" target="_blank"
                       style="display:inline-block; background:#C9A227; color:#0D1B2A; text-decoration:none;
                              padding:12px 28px; border-radius:6px; font-weight:700; font-size:14px;">
                      View Tweet on X
                    </a>
                  </td>
                </tr>
                {image_section}
              </table>
            </td>
          </tr>
          <tr>
            <td style="background:#061020; padding:16px 32px; border-top:1px solid #1E3A5F;">
              <p style="margin:0; color:#4A6A8A; font-size:12px; text-align:center;">
                Sent by {handle_name}_X_Automation | Tweet ID: {tweet_id}
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_failure_notification(
    error_reason: str,
    step_name: str,
    topic: str,
    topic_source: str,
    sender_email: str,
    sender_password: str,
    recipient_email: str,
    handle: str = "@Bot",
    handle_name: str = "Bot",
) -> bool:
    subject = f"Bot Run Failed — {step_name} | {handle}"

    plain_body = f"""{handle} — Bot Run FAILED
================================

Failed Step: {step_name}

ERROR:
{error_reason}

Topic Being Processed: {topic}
Topic Source: {topic_source}

---
Sent by {handle_name}_X_Automation
"""

    msg = MIMEMultipart("related")
    msg["Subject"] = subject
    msg["From"] = f"{handle_name} Bot <{sender_email}>"
    msg["To"] = recipient_email

    alternative = MIMEMultipart("alternative")
    alternative.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(alternative)

    try:
        with smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender_email, sender_password)
            server.send_message(msg)
        logger.info(f"Failure alert email sent to {recipient_email}")
        return True
    except Exception as e:
        logger.warning(f"Could not send failure alert email: {type(e).__name__}: {e}")
        return False


def send_confirmation(
    topic: str,
    topic_source: str,
    tweet_text: str,
    tweet_id: str,
    sender_email: str,
    sender_password: str,
    recipient_email: str,
    infographic_path: Optional[str] = None,
    handle: str = "@Bot",
    handle_name: str = "Bot",
) -> bool:
    tz_offset = 4  # Default GST
    local_tz = timezone(timedelta(hours=tz_offset))
    timestamp = datetime.now(local_tz).strftime("%A, %d %B %Y at %I:%M %p")

    tweet_url = f"https://twitter.com/i/web/status/{tweet_id}"
    has_image = infographic_path and Path(infographic_path).exists()

    subject = f"Tweet Published — {topic[:50]} | {handle}"

    html_body = _build_html_body(
        topic=topic,
        topic_source=topic_source,
        tweet_text=tweet_text,
        tweet_url=tweet_url,
        tweet_id=tweet_id,
        timestamp=timestamp,
        has_image=bool(has_image),
        handle=handle,
        handle_name=handle_name,
    )
    plain_body = f"""{handle} — Tweet Published
================================

Time: {timestamp}
Topic: {topic} ({topic_source})

TWEET ({len(tweet_text)}/280 chars):
---
{tweet_text}
---

View on X: {tweet_url}
Tweet ID: {tweet_id}

---
Sent by {handle_name}_X_Automation
"""

    msg = MIMEMultipart("related")
    msg["Subject"] = subject
    msg["From"] = f"{handle_name} Bot <{sender_email}>"
    msg["To"] = recipient_email

    alternative = MIMEMultipart("alternative")
    alternative.attach(MIMEText(plain_body, "plain", "utf-8"))
    alternative.attach(MIMEText(html_body, "html", "utf-8"))
    msg.attach(alternative)

    if has_image:
        try:
            with open(infographic_path, "rb") as img_file:
                img_data = img_file.read()
            mime_img = MIMEImage(img_data, "png")
            mime_img.add_header("Content-ID", "<infographic>")
            mime_img.add_header("Content-Disposition", "inline", filename="infographic.png")
            msg.attach(mime_img)
        except Exception as e:
            logger.warning(f"Could not attach infographic to email: {e}")

    try:
        with smtplib.SMTP(GMAIL_SMTP_HOST, GMAIL_SMTP_PORT, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender_email, sender_password)
            server.send_message(msg)
        logger.info(f"Confirmation email sent to {recipient_email}")
        return True
    except smtplib.SMTPAuthenticationError:
        logger.warning("Email auth failed. Check EMAIL_SENDER and EMAIL_SENDER_PASSWORD.")
        return False
    except Exception as e:
        logger.warning(f"Email error: {type(e).__name__}: {e}")
        return False
