"""Owner-only local statusline diagnostic. No network, raw payloads or quota inference."""
import fcntl
import json
import os
import stat
import time
from pathlib import Path

WINDOWS = ("five_hour", "seven_day")
MAX_BYTES = 256 * 1024


def extract_limits(payload):
    raw = payload.get("rate_limits") if isinstance(payload, dict) else None
    result = {}
    if not isinstance(raw, dict):
        return result
    for window in WINDOWS:
        value = raw.get(window)
        if not isinstance(value, dict):
            continue
        fields = {}
        percentage = value.get("used_percentage")
        if type(percentage) in (int, float) and 0 <= percentage <= 100:
            fields["used_percentage"] = percentage
        reset = value.get("resets_at")
        if type(reset) is int and 0 < reset <= 253402300799:
            fields["resets_at"] = reset
        if fields:
            result[window] = fields
    return result


def observation(payload, model_family=None, *, now=None):
    return {
        "event": "statusline",
        "observed_at": time.time() if now is None else now,
        "model": model_family if model_family in ("claude-opus", "claude-sonnet", "claude-haiku") else None,
        "rate_limits": extract_limits(payload),
    }


def append_local(root, record):
    """Bounded private file, never overwrite or follow a symlink."""
    directory = Path(root) / ".pw-probe"
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise OSError("Unsafe diagnostic directory")
    path = directory / "statusline.jsonl"
    line = (json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n").encode()
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "wb", buffering=0) as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise OSError("Diagnostic file must be private and regular")
        if info.st_size + len(line) > MAX_BYTES:
            raise OSError("Diagnostic log full")
        stream.write(line)


def display(record):
    parts = []
    for window, label in zip(WINDOWS, ("5h", "7d")):
        value = record["rate_limits"].get(window, {}).get("used_percentage")
        parts.append(f"{label}: {value}%" if value is not None else f"{label}: unavailable")
    return "PW local meter | " + " | ".join(parts)
