import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "probe"))
from status_meter import extract_limits, observation, append_local, display


def test_precise_optional_fields_and_privacy():
    data = {"session_id": "private", "transcript_path": "/private",
            "rate_limits": {"five_hour": {"used_percentage": 23.5, "resets_at": 1800000000,
                                         "unknown": "private"},
                            "seven_day": {"used_percentage": 0},
                            "spend_limit": {"used_usd": 12}}}
    r = observation(data, "claude-opus", now=1799999000)
    assert r == {"event": "statusline", "observed_at": 1799999000,
                 "model": "claude-opus", "rate_limits": {
                     "five_hour": {"used_percentage": 23.5, "resets_at": 1800000000},
                     "seven_day": {"used_percentage": 0}}}
    assert display(r) == "PW local meter | 5h: 23.5% | 7d: 0%"
    assert "private" not in json.dumps(r)


def test_missing_is_not_zero_and_invalid_values():
    assert extract_limits({}) == {}
    assert extract_limits({"rate_limits": {"five_hour": {"used_percentage": True, "resets_at": 0},
                                          "seven_day": {"used_percentage": float("nan"), "resets_at": False}}}) == {}
    assert extract_limits({"rate_limits": {"five_hour": {"used_percentage": 101, "resets_at": 1800000000}}}) == {
        "five_hour": {"resets_at": 1800000000}}
    assert "unavailable" in display(observation({}))


def test_private_bounded_append(tmp_path, monkeypatch):
    import status_meter
    r = observation({}, now=1)
    append_local(tmp_path, r)
    path = tmp_path / ".pw-probe" / "statusline.jsonl"
    assert json.loads(path.read_text()) == r
    assert path.stat().st_mode & 0o077 == 0
    monkeypatch.setattr(status_meter, "MAX_BYTES", path.stat().st_size)
    with pytest.raises(OSError):
        append_local(tmp_path, r)
    assert json.loads(path.read_text()) == r


def test_reject_symlink(tmp_path):
    d = tmp_path / ".pw-probe"
    d.mkdir()
    other = tmp_path / "other"
    other.write_text("unchanged")
    (d / "statusline.jsonl").symlink_to(other)
    with pytest.raises(OSError):
        append_local(tmp_path, observation({}))
    assert other.read_text() == "unchanged"


def test_local_entrypoint_and_scheduled_mode(tmp_path, monkeypatch):
    import os
    import shutil
    import subprocess
    source = Path(__file__).resolve().parents[1] / "probe"
    target = tmp_path / "probe"
    target.mkdir()
    for name in ("telemetry.py", "status_meter.py"):
        shutil.copyfile(source / name, target / name)
    payload = json.dumps({"model": {"id": "claude-opus-5-5"},
                          "rate_limits": {"five_hour": {"used_percentage": 12.5}}})
    command = [sys.executable, str(target / "telemetry.py"), "statusline"]
    env = dict(os.environ, PW_PROBE_MODE="scheduled-synthetic")
    r = subprocess.run(command, input=payload, text=True, capture_output=True, env=env, check=True)
    assert not (tmp_path / ".pw-probe").exists()
    env["PW_PROBE_MODE"] = "local-meter"
    r = subprocess.run(command, input=payload, text=True, capture_output=True, env=env, check=True)
    assert "12.5%" in r.stdout
    data = json.loads((tmp_path / ".pw-probe" / "statusline.jsonl").read_text())
    assert data["model"] == "claude-opus"
    assert data["rate_limits"]["five_hour"]["used_percentage"] == 12.5


def test_unsupported_interrupt_hook_not_registered():
    settings = json.loads((Path(__file__).resolve().parents[1] / '.claude/settings.json').read_text())
    assert 'Interrupt' not in settings['hooks']
    assert {'StopFailure', 'SessionEnd', 'Stop'} <= set(settings['hooks'])
