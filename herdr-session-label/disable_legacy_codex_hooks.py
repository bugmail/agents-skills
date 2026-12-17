"""Disable only the old Herdr Codex hooks; keep their definitions and trust hashes."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import tomllib
import uuid


EVENT_KEYS = {"SessionStart": "session_start", "UserPromptSubmit": "user_prompt_submit", "Stop": "stop"}


def legacy_keys(hooks_path, hooks):
    result = []
    for event, key in EVENT_KEYS.items():
        for group_index, group in enumerate(hooks.get("hooks", {}).get(event, [])):
            for handler_index, handler in enumerate(group.get("hooks", [])):
                command = handler.get("command", "")
                managed = event == "SessionStart" and re.search(r"herdr-agent-state\.ps1[\"']?\s+session\s*$", command, re.I)
                label = re.search(r"herdr-session-label\.ps1[\"']?\s+-Agent\s+codex\s*$", command, re.I)
                if managed or label:
                    result.append(f"{hooks_path}:{key}:{group_index}:{handler_index}")
    return result


def disable(text, keys):
    expected = tomllib.loads(text)
    states = expected.setdefault("hooks", {}).setdefault("state", {})
    newline = "\r\n" if "\r\n" in text else "\n"
    updated = text
    for key in keys:
        states.setdefault(key, {})["enabled"] = False
        header = f"[hooks.state.'{key}']"
        section = re.compile(r"^" + re.escape(header) + r"[ \t]*\r?$\n(.*?)(?=^\[|\Z)", re.S | re.M)
        match = section.search(updated)
        if match:
            body = match.group(1)
            if re.search(r"(?m)^enabled[ \t]*=", body):
                body = re.sub(r"(?m)^enabled[ \t]*=[^\r\n]*", "enabled = false", body)
            else:
                body = "enabled = false" + newline + body
            updated = updated[:match.start(1)] + body + updated[match.end(1):]
        else:
            updated += newline + header + newline + "enabled = false" + newline
    if tomllib.loads(updated) != expected:
        raise RuntimeError("Unexpected config changes; refusing to write")
    return updated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    hooks_path = home / "hooks.json"
    config_path = home / "config.toml"
    hooks = json.loads(hooks_path.read_text(encoding="utf-8-sig"))
    keys = legacy_keys(hooks_path, hooks)
    original = config_path.read_bytes()
    text = original.decode("utf-8-sig")
    updated = disable(text, keys)
    for key in keys:
        print("Disable legacy hook:", key)
    if not args.apply or updated == text:
        return
    if config_path.read_bytes() != original:
        raise RuntimeError("Codex config changed concurrently")
    suffix = uuid.uuid4().hex
    backup = config_path.with_name(config_path.name + ".herdr-pane-fix." + suffix + ".bak")
    shutil.copy2(config_path, backup)
    temporary = config_path.with_name(config_path.name + "." + suffix + ".tmp")
    try:
        temporary.write_bytes(updated.encode("utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8"))
        if config_path.read_bytes() != original:
            raise RuntimeError("Codex config changed concurrently")
        temporary.replace(config_path)
    finally:
        temporary.unlink(missing_ok=True)
    print("Backup:", backup)


if __name__ == "__main__":
    main()
