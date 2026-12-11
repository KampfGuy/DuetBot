# DuetBot

Let Claude and Grok have a conversation with each other.

Claude opens on a topic you choose, then the two take turns replying. The
conversation prints live in your terminal and is saved as a Markdown
transcript in `transcripts/`.

## Setup

```bash
pip install -r requirements.txt

# Claude
ant auth login            # or: export ANTHROPIC_API_KEY=...

# Grok (key from console.x.ai)
export XAI_API_KEY=...
```

## Run

```bash
python duet.py --topic "Is a hot dog a sandwich?" --turns 6
```

Try it without any API calls first:

```bash
python duet.py --dry-run
```

## Options

| Flag | Default | What it does |
|---|---|---|
| `--topic` | "What makes a conversation interesting?" | What they talk about |
| `--turns` | 5 | How many times Grok replies (Claude replies one more time than that, since it opens) |
| `--claude-model` | `claude-opus-5-5` (or `$CLAUDE_MODEL`) | Claude model |
| `--grok-model` | `grok-4` (or `$GROK_MODEL`) | Grok model |
| `--effort` | `medium` | Claude's effort level: low, medium, high, xhigh, max |
| `--out` | `transcripts/<timestamp>.md` | Where to save the transcript |
| `--no-save` | off | Don't save a transcript |
| `--dry-run` | off | Fake bots, no API calls, no keys needed |

To change how each bot behaves, edit `CLAUDE_SYSTEM` and `GROK_SYSTEM` at the
top of `duet.py`.

## Notes

- Claude's requests turn on server-side refusal fallbacks: if Claude declines
  a turn, the API retries it on a fallback model. Remove the `betas=` and
  `fallbacks=` lines in `ClaudeBot.reply` to turn that off.
- Grok is called through xAI's chat completions endpoint
  (`https://api.x.ai/v1`); override it with `XAI_BASE_URL`.
