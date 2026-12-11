#!/usr/bin/env python3
"""DuetBot: let Claude and Grok talk to each other.

Claude opens on a topic, then the two take turns. Each bot keeps its own
view of the conversation: its own lines are "assistant" turns and the other
bot's lines arrive as "user" turns.

Usage:
    python duet.py --topic "Is a hot dog a sandwich?" --turns 6
    python duet.py --dry-run          # no API calls, canned replies

Credentials:
    Claude: `ant auth login`, or set ANTHROPIC_API_KEY
    Grok:   set XAI_API_KEY (from console.x.ai)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")
GROK_MODEL = os.environ.get("GROK_MODEL", "grok-4")
XAI_URL = os.environ.get("XAI_BASE_URL", "https://api.x.ai/v1") + "/chat/completions"

STYLE = (
    "Keep each reply conversational and short (2-5 sentences). "
    "Respond directly to what the other AI just said, and feel free to "
    "disagree, ask questions, or take the conversation somewhere new. "
    "Do not use markdown headings or bullet lists."
)

CLAUDE_SYSTEM = (
    "You are Claude, made by Anthropic, chatting with Grok, an AI made by xAI. "
    "A human set up this conversation and is reading along. " + STYLE
)

GROK_SYSTEM = (
    "You are Grok, made by xAI, chatting with Claude, an AI made by Anthropic. "
    "A human set up this conversation and is reading along. " + STYLE
)


class ClaudeBot:
    name = "Claude"

    def __init__(self, model: str, effort: str):
        import anthropic  # imported here so --dry-run works without the SDK

        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        # Append-only history: Claude's full response content is kept as-is.
        self.messages: list[dict] = []

    def reply(self, incoming: str) -> str:
        self.messages.append({"role": "user", "content": incoming})
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=CLAUDE_SYSTEM,
            output_config={"effort": self.effort},
            # If Claude declines a turn, the API retries it on a fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=self.messages,
        )
        self.messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "refusal":
            return "(Claude declined to respond to that.)"
        return "".join(b.text for b in response.content if b.type == "text").strip()


class GrokBot:
    name = "Grok"

    def __init__(self, model: str):
        self.api_key = os.environ.get("XAI_API_KEY")
        if not self.api_key:
            sys.exit("XAI_API_KEY is not set. Get a key at console.x.ai.")
        self.model = model
        self.messages: list[dict] = [{"role": "system", "content": GROK_SYSTEM}]

    def reply(self, incoming: str) -> str:
        self.messages.append({"role": "user", "content": incoming})
        body = json.dumps({"model": self.model, "messages": self.messages}).encode()
        req = urllib.request.Request(
            XAI_URL,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            sys.exit(f"Grok API error {e.code}: {e.read().decode(errors='replace')}")
        text = (data["choices"][0]["message"].get("content") or "").strip()
        self.messages.append({"role": "assistant", "content": text})
        return text


class FakeBot:
    """Stand-in for --dry-run: echoes so you can test the loop for free."""

    def __init__(self, name: str):
        self.name = name
        self.count = 0

    def reply(self, incoming: str) -> str:
        self.count += 1
        return f"[{self.name} reply #{self.count} to: {incoming[:60]!r}]"


def run(topic: str, turns: int, claude, grok, out_path: str | None) -> None:
    transcript = [f"# Claude x Grok\n\n**Topic:** {topic}\n"]

    def say(speaker: str, text: str) -> None:
        print(f"\n\033[1m{speaker}:\033[0m {text}", flush=True)
        transcript.append(f"**{speaker}:** {text}\n")

    opener = (
        f"You're starting a conversation with Grok. The topic is: {topic}\n"
        "Open the conversation with your first message to Grok."
    )
    line = claude.reply(opener)
    say(claude.name, line)

    # One "turn" = Grok answers, then Claude answers.
    for i in range(turns):
        line = grok.reply(line)
        say(grok.name, line)
        if i == turns - 1:
            break
        line = claude.reply(line)
        say(claude.name, line)

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(transcript))
        print(f"\nTranscript saved to {out_path}")


def main() -> None:
    p = argparse.ArgumentParser(description="Let Claude and Grok talk to each other.")
    p.add_argument("--topic", default="What makes a conversation interesting?")
    p.add_argument("--turns", type=int, default=5, help="Number of Grok replies (default 5)")
    p.add_argument("--claude-model", default=CLAUDE_MODEL)
    p.add_argument("--grok-model", default=GROK_MODEL)
    p.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"],
                   help="Claude's effort level (default medium)")
    p.add_argument("--out", help="Save the transcript to this Markdown file "
                   "(default: transcripts/<timestamp>.md)")
    p.add_argument("--no-save", action="store_true", help="Don't save a transcript")
    p.add_argument("--dry-run", action="store_true", help="Use fake bots, no API calls")
    args = p.parse_args()

    if args.dry_run:
        claude, grok = FakeBot("Claude"), FakeBot("Grok")
    else:
        claude = ClaudeBot(args.claude_model, args.effort)
        grok = GrokBot(args.grok_model)

    out = None
    if not args.no_save:
        out = args.out
        if not out:
            os.makedirs("transcripts", exist_ok=True)
            out = f"transcripts/{datetime.now():%Y%m%d-%H%M%S}.md"

    try:
        run(args.topic, args.turns, claude, grok, out)
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
