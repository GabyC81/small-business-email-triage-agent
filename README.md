# Bayside Marine Repair: Email Triage Agent

A small portfolio project by Gabriel Crause.

## What it does

A fictional small boat repair shop, Bayside Marine Repair, gets customer email. This program reads 12 sample emails from `sample_data/emails.json` and, for each one:

1. Classifies the intent: quote request, booking, complaint, billing, or spam.
2. Sets the urgency: low, normal, or high.
3. Drafts a short reply.

Urgent complaints are not answered automatically. They are handed to a human with a note in `escalations/`. Spam gets no reply.

Every other draft waits for a person. At the approval step you approve, edit, or reject each draft. Only approved replies are written, as `.txt` files in `outbox/`. Nothing is ever emailed.

## Why the approval gate matters

A language model can misread a customer, promise something the shop cannot deliver, or write the wrong tone to an upset customer. Keeping a person between the draft and the outbox means a mistake costs a few seconds of review instead of a lost customer. The code backs this up: the agents are only allowed to use `list_inbox`, `get_email` and `save_draft`. The `send_approved` tool is hidden from them with a tool filter, so only the approval step in `main.py` can write to the outbox.

## Architecture

```mermaid
flowchart LR
    A[sample_data/emails.json] --> M[Custom MCP server]
    T[Triage Agent] -- list_inbox, get_email --> M
    T -- handoff with classification --> D[Reply Drafter Agent]
    D -- get_email, save_draft --> M
    T -- urgent complaint --> H[escalations/ note for a human]
    M --> DR[drafts/]
    DR --> P{Human approval: approve, edit, reject}
    P -- approved --> S[send_approved]
    S --> O[outbox/*.txt]
```

- **Triage Agent** (OpenAI Agents SDK) reads each email through MCP, classifies it, and hands off to the Reply Drafter with a Pydantic `Triage` object (structured output on the handoff).
- **Reply Drafter Agent** reads the email, writes the reply, saves it with `save_draft`, and returns a Pydantic `DraftReply`.
- **Custom MCP server** (`mcp_server.py`, built with FastMCP from the official MCP Python SDK) runs as a separate process over stdio and exposes `list_inbox`, `get_email`, `save_draft` and `send_approved`.
- **Cost guard**: token usage is counted after every email and the run stops if the estimated spend passes $0.25.

## How to run it

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Dry run: stubbed model, no API calls, approves every draft automatically
python main.py --dry-run --auto-approve-demo

# Real run with the OpenAI API (needs OPENAI_API_KEY in your environment)
export OPENAI_API_KEY=your-key-here
python main.py --auto-approve-demo

# Real run where you approve, edit or reject each draft yourself
python main.py

# Tests (no API calls)
pytest -q
```

A transcript of a real run is in `DEMO.md`.

## What is real and what is synthetic

- **Real**: the agent runs, the handoff, the MCP server and its stdio connection, the structured outputs, the cost guard, the approval step and the files written to `drafts/`, `escalations/` and `outbox/`.
- **Synthetic**: the business, the customers, the email addresses (all on example.com, example.net or example.org) and every email. No real people or contact details are used.
- **Stubbed**: in `--dry-run`, keyword rules stand in for the model so the pipeline can be tried without an API key.

## Limitations

- It works on a fixed JSON file, not a real mailbox. There is no Gmail or IMAP connection.
- "Sending" means writing a text file to `outbox/`.
- The model can still misclassify or write a reply that states something the shop never said, which is exactly why a person reviews every draft.
- The escalation rule (urgent complaint) depends on the model's judgment of urgency.
- The cost estimate uses gpt-4.1-mini list prices written in `main.py` and must be updated if prices change.
- The MCP Python SDK 2.x renamed FastMCP, so `requirements.txt` pins `mcp` 1.x, where `mcp.server.fastmcp.FastMCP` exists.
