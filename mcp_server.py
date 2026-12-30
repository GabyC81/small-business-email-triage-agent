"""Custom MCP server for the Bayside Marine Repair inbox.

Runs over stdio. The agents may only use list_inbox, get_email and save_draft.
send_approved is hidden from the agents by a tool filter in main.py; only the
human approval step calls it, and it writes a .txt file to outbox/.
Nothing is ever emailed.
"""
import json
import os
import re
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent
INBOX = Path(os.environ.get("TRIAGE_INBOX", ROOT / "sample_data" / "emails.json"))
DRAFTS = Path(os.environ.get("TRIAGE_DRAFTS", ROOT / "drafts"))
OUTBOX = Path(os.environ.get("TRIAGE_OUTBOX", ROOT / "outbox"))

mcp = FastMCP("bayside-inbox")


def _load() -> list[dict]:
    return json.loads(INBOX.read_text())


def _safe_id(email_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,20}", email_id):
        raise ValueError(f"Invalid email id: {email_id!r}")
    return email_id


def _find(email_id: str) -> dict:
    for e in _load():
        if e["id"] == _safe_id(email_id):
            return e
    raise ValueError(f"No email with id {email_id!r}")


@mcp.tool()
def list_inbox() -> list[dict]:
    """List every email in the inbox with its id, sender and subject."""
    return [{"id": e["id"], "from_name": e["from_name"], "subject": e["subject"]} for e in _load()]


@mcp.tool()
def get_email(email_id: str) -> dict:
    """Return the full email (sender, subject, body) for one email id."""
    return _find(email_id)


@mcp.tool()
def save_draft(email_id: str, reply_body: str, intent: str, urgency: str) -> str:
    """Save a drafted reply for human review. This does not send anything."""
    _find(email_id)
    DRAFTS.mkdir(parents=True, exist_ok=True)
    (DRAFTS / f"{email_id}.json").write_text(json.dumps(
        {"email_id": email_id, "reply_body": reply_body, "intent": intent, "urgency": urgency}, indent=2))
    return f"Draft saved for {email_id}. Awaiting human approval."


@mcp.tool()
def send_approved(email_id: str, approved_body: str) -> str:
    """Write a human-approved reply to outbox/. Only the approval step calls this."""
    email = _find(email_id)
    OUTBOX.mkdir(parents=True, exist_ok=True)
    (OUTBOX / f"{email_id}.txt").write_text(
        f"To: {email['from_name']} <{email['from_email']}>\nSubject: Re: {email['subject']}\n\n{approved_body}\n")
    return f"Approved reply for {email_id} written to outbox/{email_id}.txt"


if __name__ == "__main__":
    mcp.run(transport="stdio")
