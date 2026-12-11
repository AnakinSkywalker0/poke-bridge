# poke-bridge

A tiny local [MCP](https://modelcontextprotocol.io) server that lets Claude (Desktop or Code) text
your phone through your [Poke](https://poke.com) assistant.

It adds one tool, `notify_poke(message)`. Ask Claude to "ping my phone", "text me when the build
finishes" or "tell Poke …", and Poke sends the message to your phone.

> Unofficial community project, not affiliated with Poke or Anthropic.

- Single-file Python server. [`uv`](https://docs.astral.sh/uv/) installs its dependencies.
- Your API key stays in the OS credential store: macOS Keychain, Windows Credential Manager or Linux
  Secret Service. It is never written to Claude's config.
- The key is only ever sent to `https://poke.com`.
- Retries on 429 and 5xx responses, and returns clear errors to Claude.

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/)
  - macOS: `brew install uv`
  - Windows: `winget install astral-sh.uv`
  - Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- A Poke **V2 API key**: https://poke.com/kitchen → API Keys → Add API Key. Copy it right away,
  because it's shown only once.
- Claude Desktop and/or Claude Code

## Install (any OS)

```bash
git clone https://github.com/AnakinSkywalker0/poke-bridge.git
cd poke-bridge
uv run install.py
```

The installer:
1. copies `poke_bridge.py` to `~/.poke/`
2. asks for your API key (hidden input) and stores it in the OS credential store
3. adds a `poke` entry to Claude Desktop's `claude_desktop_config.json`, after making a timestamped
   backup
4. registers the server with Claude Code (`claude mcp add --scope user`) if the `claude` CLI is
   installed
5. offers to send a test message to your phone

Then **fully quit and reopen Claude Desktop**.

Options: `--skip-key`, `--replace-key`, `--skip-desktop`, `--skip-code`, `--no-test`.

To rotate the key, run `uv run install.py --replace-key --skip-desktop --skip-code`. No restart is
needed, because the key is read on every send.

## Manual setup

Claude Desktop config locations:

| OS | Path |
|---|---|
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` |

```json
{
  "mcpServers": {
    "poke": {
      "command": "/absolute/path/to/uv",
      "args": ["run", "--quiet", "--script", "/absolute/path/to/.poke/poke_bridge.py"]
    }
  }
}
```

Use absolute paths, because Claude Desktop doesn't expand `~` or use your shell's `PATH`. Find uv
with `which uv` (macOS/Linux) or `where uv` (Windows).

### Where the key is read from (first match wins)

1. `POKE_API_KEY` env var. You can set it under `"env"` in the config above, for example on a
   headless Linux machine with no credential store.
2. The OS credential store, service `poke-api-key`, account = your username.
3. macOS only: any Keychain item with service `poke-api-key`. You can store one with:
   ```bash
   security add-generic-password -U -a "$USER" -s poke-api-key -w "$(pbpaste | tr -d '[:space:]')"
   ```

Have a legacy `pk_` key from Settings → Advanced? Set
`"env": {"POKE_API_URL": "https://poke.com/api/v1/inbound-sms/webhook"}`. That endpoint is
deprecated, so prefer a Kitchen key.

## Test from the command line

```bash
uv run --script ~/.poke/poke_bridge.py --send "hello from my laptop"
```

## Telling Claude when to use it

The tool's description already covers the basics. For stricter behavior, add
[`CLAUDE-snippet.md`](CLAUDE-snippet.md) to your Claude Project instructions or `~/.claude/CLAUDE.md`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Error 401` | The key is invalid or revoked. Create a new one in Kitchen and run `install.py --replace-key`. Check the key's length: copying the wrong text is a common cause. |
| Tool doesn't appear in Claude | Fully quit and reopen Claude Desktop. Check the log: macOS `~/Library/Logs/Claude/mcp-server-poke.log`, Windows `%APPDATA%\Claude\logs\`. |
| `No Poke API key found` | Run `uv run install.py` again, or set `POKE_API_KEY` in the server's `env`. |
| `uv not found` | Install uv (see Requirements). |

## License

MIT
