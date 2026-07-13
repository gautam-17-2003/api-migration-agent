"""Notification service for HITL review requests via Gmail SMTP.

Sends an HTML email with the migration diff summary and
approve/reject callback links.
"""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from src.config import get_settings

logger = logging.getLogger(__name__)


def send_review_request(
    thread_id: str,
    repo_url: str,
    rule_id: str,
    diff_summary: str,
    test_summary: str,
    iterations: int,
    server_base_url: str = "http://localhost:8000",
) -> bool:
    """Send an HITL review email via Gmail SMTP.

    Parameters
    ----------
    thread_id : str
        The LangGraph thread ID for this migration run.
    repo_url : str
        The repository being migrated.
    rule_id : str
        The migration rule applied.
    diff_summary : str
        Unified diff or summary of changes.
    test_summary : str
        Test execution results.
    iterations : int
        Number of self-correction iterations used.
    server_base_url : str
        Base URL of the FastAPI server for callback links.

    Returns
    -------
    bool
        True if the email was sent successfully.
    """
    settings = get_settings()

    if not settings.gmail_sender or not settings.gmail_app_password:
        logger.warning("Gmail not configured — skipping email notification")
        return False

    approve_url = f"{server_base_url}/approval/{thread_id}?decision=approved"
    reject_url = f"{server_base_url}/approval/{thread_id}?decision=rejected"

    html_body = f"""
    <html>
    <body style="font-family: 'Segoe UI', Arial, sans-serif; background: #f5f5f5; padding: 20px;">
      <div style="max-width: 700px; margin: 0 auto; background: white; border-radius: 8px;
                  box-shadow: 0 2px 8px rgba(0,0,0,0.1); overflow: hidden;">

        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                    padding: 24px 32px; color: white;">
          <h1 style="margin: 0; font-size: 22px;">🤖 Migration Review Request</h1>
          <p style="margin: 8px 0 0 0; opacity: 0.9;">Autonomous API Migration Agent</p>
        </div>

        <div style="padding: 24px 32px;">
          <table style="width: 100%; border-collapse: collapse; margin-bottom: 20px;">
            <tr>
              <td style="padding: 8px 0; color: #666; width: 140px;"><strong>Repository:</strong></td>
              <td style="padding: 8px 0;"><code>{repo_url}</code></td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #666;"><strong>Migration Rule:</strong></td>
              <td style="padding: 8px 0;"><code>{rule_id}</code></td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #666;"><strong>Iterations Used:</strong></td>
              <td style="padding: 8px 0;">{iterations}</td>
            </tr>
            <tr>
              <td style="padding: 8px 0; color: #666;"><strong>Thread ID:</strong></td>
              <td style="padding: 8px 0;"><code style="font-size: 12px;">{thread_id}</code></td>
            </tr>
          </table>

          <h3 style="color: #333; border-bottom: 1px solid #eee; padding-bottom: 8px;">
            📝 Test Results
          </h3>
          <pre style="background: #f8f9fa; padding: 16px; border-radius: 6px;
                      overflow-x: auto; font-size: 13px; line-height: 1.5;">{test_summary}</pre>

          <h3 style="color: #333; border-bottom: 1px solid #eee; padding-bottom: 8px;">
            📄 Changes Summary
          </h3>
          <pre style="background: #f8f9fa; padding: 16px; border-radius: 6px;
                      overflow-x: auto; font-size: 13px; line-height: 1.5;
                      max-height: 400px;">{_truncate(diff_summary, 3000)}</pre>

          <div style="margin-top: 24px; text-align: center;">
            <a href="{approve_url}"
               style="display: inline-block; padding: 12px 32px; margin: 0 8px;
                      background: #28a745; color: white; text-decoration: none;
                      border-radius: 6px; font-weight: bold; font-size: 15px;">
              ✅ Approve
            </a>
            <a href="{reject_url}"
               style="display: inline-block; padding: 12px 32px; margin: 0 8px;
                      background: #dc3545; color: white; text-decoration: none;
                      border-radius: 6px; font-weight: bold; font-size: 15px;">
              ❌ Reject
            </a>
          </div>

          <p style="margin-top: 20px; color: #999; font-size: 12px; text-align: center;">
            Or use the API:
            <code>POST {server_base_url}/approval/{thread_id}</code>
          </p>
        </div>
      </div>
    </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Migration Agent] Review: {rule_id} — {repo_url.split('/')[-1]}"
    msg["From"] = settings.gmail_sender
    msg["To"] = settings.gmail_recipient
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(settings.gmail_sender, settings.gmail_app_password)
            server.send_message(msg)
        logger.info("Review email sent to %s for thread %s", settings.gmail_recipient, thread_id)
        return True
    except Exception as exc:
        logger.error("Failed to send review email: %s", exc)
        return False


def _truncate(text: str, max_chars: int) -> str:
    """Truncate text with an indicator if it exceeds *max_chars*."""
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n\n... [truncated — see full diff in PR]"
