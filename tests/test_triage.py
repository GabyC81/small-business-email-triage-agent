"""Tests for the MCP tools and the dry-run path. No API calls are made."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import main  # noqa: E402
import mcp_server  # noqa: E402


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    monkeypatch.setattr(mcp_server, "DRAFTS", tmp_path / "drafts")
    monkeypatch.setattr(mcp_server, "OUTBOX", tmp_path / "outbox")
    return tmp_path


def test_inbox_has_twelve_emails():
    assert len(mcp_server.list_inbox()) == 12


def test_get_email_rejects_unknown_and_unsafe_ids():
    assert mcp_server.get_email("E01")["subject"]
    for bad in ("E99", "../etc"):
        with pytest.raises(ValueError):
            mcp_server.get_email(bad)


def test_save_draft_does_not_write_outbox(workdir):
    mcp_server.save_draft("E01", "Hello", "quote_request", "low")
    assert (workdir / "drafts" / "E01.json").exists()
    assert not (workdir / "outbox").exists()


def test_send_approved_writes_outbox_txt(workdir):
    mcp_server.send_approved("E02", "Approved text")
    text = (workdir / "outbox" / "E02.txt").read_text()
    assert "Approved text" in text and "Subject: Re:" in text


def test_tools_are_exposed_over_mcp():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def names():
        params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "mcp_server.py")])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                return sorted(t.name for t in (await s.list_tools()).tools)

    assert asyncio.run(names()) == ["get_email", "list_inbox", "save_draft", "send_approved"]


def test_dry_run_end_to_end():
    proc = subprocess.run([sys.executable, "main.py", "--dry-run", "--auto-approve-demo"],
                          cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert "Estimated spend: $0.0000" in proc.stdout
    outbox = {p.stem for p in (ROOT / "outbox").glob("*.txt")}
    escalated = {p.stem for p in (ROOT / "escalations").glob("*.txt")}
    drafts = {p.stem for p in (ROOT / "drafts").glob("*.json")}
    assert outbox and outbox == drafts
    assert escalated == {"E04", "E11"}
    assert not outbox & escalated


def test_cost_guard_stops_over_budget():
    class U:
        input_tokens, output_tokens = 1_000_000, 0

    guard = main.CostGuard()
    guard.check()
    guard.add(U())
    with pytest.raises(RuntimeError):
        guard.check()
