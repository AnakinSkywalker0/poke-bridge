#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["keyring>=24"]
# ///
"""Install the Poke bridge MCP server on macOS, Windows or Linux.

  uv run install.py            # full setup: copy, store key, register with Claude, test
  uv run install.py --help     # options

Steps:
  1. Copy poke_bridge.py to ~/.poke/
  2. Store your Poke API key in the OS credential store (hidden prompt)
  3. Register the server in Claude Desktop's claude_desktop_config.json (with a backup)
  4. Register it with Claude Code (`claude mcp add`) if the `claude` CLI is installed
  5. Optionally send a test message to your phone
"""

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

SERVICE = "poke-api-key"
HERE = Path(__file__).resolve().parent
INSTALL_DIR = Path.home() / ".poke"
BRIDGE = INSTALL_DIR / "poke_bridge.py"


def say(msg: str) -> None:
    print(f"→ {msg}")


def desktop_config_path() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Claude/claude_desktop_config.json"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Claude/claude_desktop_config.json"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Claude/claude_desktop_config.json"


def find_uv() -> str:
    # Claude Desktop does not inherit your shell PATH, so the config needs an absolute path.
    uv = shutil.which("uv")
    candidates = [uv] if uv else []
    candidates += [
        str(Path.home() / ".local/bin/uv"),
        "/opt/homebrew/bin/uv",
        "/usr/local/bin/uv",
        str(Path.home() / ".cargo/bin/uv"),
        str(Path.home() / ".local/bin/uv.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            # absolute, but keep symlinks (e.g. /opt/homebrew/bin/uv survives `brew upgrade`)
            return os.path.abspath(c)
    sys.exit("uv not found. Install it first: https://docs.astral.sh/uv/getting-started/installation/")


def copy_bridge() -> None:
    INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        INSTALL_DIR.chmod(0o700)
    shutil.copy2(HERE / "poke_bridge.py", BRIDGE)
    say(f"Installed bridge to {BRIDGE}")


def existing_key() -> bool:
    import keyring

    try:
        if keyring.get_password(SERVICE, getpass.getuser()):
            return True
    except Exception:
        pass
    if sys.platform == "darwin":
        r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", SERVICE],
                           capture_output=True)
        return r.returncode == 0
    return False


def store_key(force: bool) -> None:
    import keyring

    if existing_key() and not force:
        ans = input(f"A Poke key is already stored ('{SERVICE}'). Replace it? [y/N] ").strip().lower()
        if ans != "y":
            say("Keeping the existing key.")
            return
    print("Create a key at https://poke.com/kitchen → API Keys → Add API Key, then paste it here.")
    print("(Input is hidden; paste once and press Enter.)")
    key = "".join(getpass.getpass("Poke API key: ").split())
    if not key:
        sys.exit("No key entered; nothing stored.")
    if key.startswith("pk_"):
        print("Note: pk_ keys are legacy V1 keys; they only work if you set POKE_API_URL to the "
              "old endpoint. A Kitchen (V2) key is recommended.")
    try:
        keyring.set_password(SERVICE, getpass.getuser(), key)
    except Exception as e:
        sys.exit(f"Could not store the key in the OS credential store ({type(e).__name__}). "
                 "On headless Linux, set POKE_API_KEY in the MCP server's env instead.")
    say(f"Stored key in the OS credential store (service '{SERVICE}', {len(key)} chars)")


def server_entry(uv: str) -> dict:
    return {"command": uv, "args": ["run", "--quiet", "--script", str(BRIDGE)]}


def register_desktop(uv: str) -> None:
    path = desktop_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    config = {}
    if path.exists():
        try:
            config = json.loads(path.read_text() or "{}")
        except json.JSONDecodeError:
            sys.exit(f"{path} is not valid JSON; fix it and re-run.")
        backup = path.with_name(path.name + f".bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        say(f"Backed up Claude Desktop config to {backup.name}")
    config.setdefault("mcpServers", {})["poke"] = server_entry(uv)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(config, indent=2) + "\n")
    os.replace(tmp, path)
    if sys.platform != "win32":
        path.chmod(0o600)
    say(f"Registered 'poke' in {path}")
    say("Fully quit and reopen Claude Desktop to load it.")


def register_code(uv: str) -> None:
    claude = shutil.which("claude")
    if not claude:
        say("Claude Code CLI not found; skipping (not needed for Claude Desktop).")
        return
    subprocess.run([claude, "mcp", "remove", "poke", "--scope", "user"], capture_output=True)
    r = subprocess.run([claude, "mcp", "add", "poke", "--scope", "user", "--",
                        uv, "run", "--quiet", "--script", str(BRIDGE)],
                       capture_output=True, text=True)
    if r.returncode == 0:
        say("Registered 'poke' with Claude Code (user scope)")
    else:
        say(f"Claude Code registration failed: {(r.stderr or r.stdout).strip()[:200]}")


def send_test(uv: str) -> None:
    r = subprocess.run([uv, "run", "--quiet", "--script", str(BRIDGE), "--send",
                        "✅ Poke bridge installed. Claude can now ping this phone."],
                       capture_output=True, text=True)
    print((r.stdout or r.stderr).strip().splitlines()[-1] if (r.stdout or r.stderr) else "No output")
    if r.returncode != 0:
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Install the Poke bridge MCP server.")
    ap.add_argument("--skip-key", action="store_true", help="don't prompt for an API key")
    ap.add_argument("--replace-key", action="store_true", help="replace a stored key without asking")
    ap.add_argument("--skip-desktop", action="store_true", help="don't edit Claude Desktop's config")
    ap.add_argument("--skip-code", action="store_true", help="don't register with Claude Code")
    ap.add_argument("--no-test", action="store_true", help="don't send a test message")
    args = ap.parse_args()

    uv = find_uv()
    copy_bridge()
    if not args.skip_key:
        store_key(args.replace_key)
    if not args.skip_desktop:
        register_desktop(uv)
    if not args.skip_code:
        register_code(uv)
    if not args.no_test:
        ans = input("Send a test message to your phone now? [Y/n] ").strip().lower()
        if ans in ("", "y", "yes"):
            send_test(uv)
    say("Done.")


if __name__ == "__main__":
    main()
