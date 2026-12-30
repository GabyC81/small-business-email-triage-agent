"""Email triage agent for a fictional small business, Bayside Marine Repair.

Usage:
  python main.py --dry-run --auto-approve-demo   # no API calls, stubbed model
  python main.py --auto-approve-demo             # real model, auto approval
  python main.py                                 # real model, asks you per draft
"""
import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent
MODEL = "gpt-4.1-mini"
# USD per 1M tokens for gpt-4.1-mini (input, output). Update if prices change.
PRICE_IN, PRICE_OUT = 0.40, 1.60
BUDGET_USD = 0.25
CLASSIFICATIONS: dict[str, "Triage"] = {}  # filled by the handoff callback

Intent = Literal["quote_request", "booking", "complaint", "billing", "spam"]
Urgency = Literal["low", "normal", "high"]


class Triage(BaseModel):
    """Classification the triage agent passes to the reply drafter on handoff."""
    email_id: str
    intent: Intent
    urgency: Urgency
    summary: str


class DraftReply(BaseModel):
    email_id: str
    reply_body: str


class CostGuard:
    def __init__(self, budget: float = BUDGET_USD):
        self.budget, self.input_tokens, self.output_tokens = budget, 0, 0

    def add(self, usage) -> None:
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens

    @property
    def spent(self) -> float:
        return (self.input_tokens * PRICE_IN + self.output_tokens * PRICE_OUT) / 1_000_000

    def check(self) -> None:
        if self.spent > self.budget:
            raise RuntimeError(f"Cost guard: estimated {self.spent:.4f} USD exceeds {self.budget:.2f} USD")


def stub_triage(email: dict) -> Triage:
    """Keyword rules used only by --dry-run, standing in for the model."""
    text = (email["subject"] + " " + email["body"]).lower()
    rules = [("spam", ["won", "click here", "rank #1"]),
             ("complaint", ["disappointed", "urgent", "stranded", "still"]),
             ("billing", ["invoice", "charged", "refund"]),
             ("booking", ["book", "schedule", "haul"]),
             ("quote_request", ["quote", "price", "cost"])]
    intent = next((i for i, words in rules if any(w in text for w in words)), "quote_request")
    urgent = any(w in text for w in ["urgent", "unsafe", "stranded", "today"])
    urgency = "high" if urgent else ("normal" if intent in ("complaint", "billing") else "low")
    return Triage(email_id=email["id"], intent=intent, urgency=urgency, summary=email["subject"])


STUB_REPLIES = {
    "quote_request": "Thanks for reaching out. We would be glad to quote this job. Could you share your boat's make, model and engine hours so we can price it accurately?",
    "booking": "Thanks for getting in touch. We can schedule this for you. Which days over the next few weeks work best?",
    "complaint": "We are sorry to hear this. We take it seriously and a member of our team will review your case and follow up with you.",
    "billing": "Thanks for flagging this. We will check the invoice against your records and get back to you with an explanation.",
    "spam": "",
}


def is_urgent_complaint(t: Triage) -> bool:
    return t.intent == "complaint" and t.urgency == "high"


def build_agents(server):
    from agents import Agent, handoff
    from agents.mcp import create_static_tool_filter

    def remember(ctx, data: Triage) -> None:
        CLASSIFICATIONS[data.email_id] = data

    drafter = Agent(
        name="Reply Drafter",
        model=MODEL,
        mcp_servers=[server],
        instructions=(
            "You draft short, polite replies for Bayside Marine Repair, a small boat repair shop. "
            "You receive an email id and its triage classification. Call get_email to read the email. "
            "Write 2 to 4 sentences and sign off as 'Bayside Marine Repair'. Never promise prices, "
            "refunds or dates, and never invent phone numbers. Then call save_draft with the email id, "
            "your reply, the intent and the urgency. Return the draft."),
        output_type=DraftReply,
    )
    triage = Agent(
        name="Triage Agent",
        model=MODEL,
        mcp_servers=[server],
        instructions=(
            "You triage customer email for Bayside Marine Repair. Call get_email for the id you are "
            "given. Classify intent as one of quote_request, booking, complaint, billing, spam and "
            "urgency as low, normal or high. If it is a complaint with high urgency (a safety issue, "
            "a stranded customer, or an angry customer asking for urgent contact), do NOT hand off: "
            "reply with ESCALATE followed by a one-line note for the shop owner. If it is spam, reply "
            "SPAM. Otherwise hand off to the Reply Drafter with your classification."),
        handoffs=[handoff(drafter, input_type=Triage, on_handoff=remember,
                          tool_description_override="Hand a classified, non-spam, non-urgent email to the reply drafter.")],
    )
    # Agents can read the inbox and save drafts, but can never call send_approved.
    server.tool_filter = create_static_tool_filter(allowed_tool_names=["list_inbox", "get_email", "save_draft"])
    return triage


def server_params() -> dict:
    return {"command": sys.executable, "args": [str(ROOT / "mcp_server.py")]}


async def call_tool(server, name: str, args: dict) -> list[str]:
    result = await server.call_tool(name, args)
    return [c.text for c in result.content if getattr(c, "text", None)]


def read_result(eid: str, result):
    """Work out what the agents decided from the run's final output."""
    out = result.final_output
    if isinstance(out, DraftReply):
        f = ROOT / "drafts" / f"{eid}.json"
        saved = json.loads(f.read_text()) if f.exists() else {}
        c = CLASSIFICATIONS.get(eid)
        intent = c.intent if c else saved.get("intent", "quote_request")
        urgency = c.urgency if c else saved.get("urgency", "normal")
        if intent not in ("quote_request", "booking", "complaint", "billing", "spam"):
            intent = "quote_request"
        if urgency not in ("low", "normal", "high"):
            urgency = "normal"
        return Triage(email_id=eid, intent=intent, urgency=urgency, summary=""), "draft", out.reply_body
    text = str(out).strip()
    if text.upper().startswith("ESCALATE"):
        t = Triage(email_id=eid, intent="complaint", urgency="high", summary="")
        return t, "escalate", text[8:].strip(" :\n")
    return Triage(email_id=eid, intent="spam", urgency="low", summary=""), "spam", text


async def run(args) -> None:
    from agents.mcp import MCPServerStdio

    for folder in ("drafts", "outbox", "escalations"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)
    emails = {e["id"]: e for e in json.loads((ROOT / "sample_data" / "emails.json").read_text())}
    guard = CostGuard()
    drafts: dict[str, str] = {}
    escalations, spam = [], []

    async with MCPServerStdio(params=server_params(), cache_tools_list=True,
                              client_session_timeout_seconds=20) as server:
        inbox = [json.loads(t) for t in await call_tool(server, "list_inbox", {})]
        print(f"MCP server connected. Inbox: {len(inbox)} emails. "
              f"Mode: {'dry-run (stubbed model, no API calls)' if args.dry_run else MODEL}\n")
        triage_agent = None if args.dry_run else build_agents(server)

        for item in inbox:
            eid = item["id"]
            if args.dry_run:
                t = stub_triage(emails[eid])
                outcome = "escalate" if is_urgent_complaint(t) else ("spam" if t.intent == "spam" else "draft")
                reply = STUB_REPLIES[t.intent]
            else:
                from agents import Runner
                guard.check()
                result = await Runner.run(triage_agent, f"Triage email {eid}.", max_turns=8)
                guard.add(result.context_wrapper.usage)
                t, outcome, reply = read_result(eid, result)

            line = f"{eid}  {t.intent:<14} {t.urgency:<6}"
            if outcome == "escalate":
                note = (reply if not args.dry_run else "") or f"Urgent complaint from {item['from_name']}: {item['subject']}. Please review and contact the customer."
                escalations.append(eid)
                (ROOT / "escalations").mkdir(exist_ok=True)
                (ROOT / "escalations" / f"{eid}.txt").write_text(
                    f"HANDOFF TO HUMAN\nEmail: {eid} from {item['from_name']}\n"
                    f"Subject: {item['subject']}\nNote: {note}\n")
                print(f"{line} -> escalated to a human")
            elif outcome == "spam":
                spam.append(eid)
                print(f"{line} -> spam, no reply drafted")
            else:
                if args.dry_run:
                    await call_tool(server, "save_draft", {"email_id": eid, "reply_body": reply,
                                                           "intent": t.intent, "urgency": t.urgency})
                drafts[eid] = reply
                print(f"{line} -> draft saved")

    print(f"\nApproval step: {len(drafts)} drafts, {len(escalations)} escalations, {len(spam)} spam")
    approved = rejected = 0
    # A separate connection without the agent tool filter, used only after a human decides.
    async with MCPServerStdio(params=server_params(), client_session_timeout_seconds=20) as server:
        for eid, body in drafts.items():
            saved = ROOT / "drafts" / f"{eid}.json"
            if saved.exists():
                body = json.loads(saved.read_text())["reply_body"]
            print(f"\n--- Draft for {eid} ---\n{body}")
            if args.auto_approve_demo:
                choice = "a"
                print("[demo] auto-approved")
            else:
                choice = input("Approve [a], edit [e], reject [r]? ").strip().lower()
                if choice == "e":
                    body = input("New reply text: ").strip() or body
                    choice = "a"
            if choice == "a":
                print((await call_tool(server, "send_approved", {"email_id": eid, "approved_body": body}))[0])
                approved += 1
            else:
                rejected += 1
                print("Rejected, nothing written.")

    print(f"\nDone. Approved to outbox/: {approved}. Rejected: {rejected}. "
          f"Escalated: {len(escalations)}. Spam: {len(spam)}.")
    print(f"Tokens: {guard.input_tokens} in, {guard.output_tokens} out. "
          f"Estimated spend: ${guard.spent:.4f} (guard ${guard.budget:.2f}).")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true", help="stub the model, make no API calls")
    p.add_argument("--auto-approve-demo", action="store_true", help="approve every draft without asking")
    args = p.parse_args()
    try:
        asyncio.run(run(args))
    except RuntimeError as e:
        print(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
