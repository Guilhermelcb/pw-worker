"""Opt-in, owner-only cloud diagnostic. Store field-presence flags, never values."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from status_meter import extract_limits

KEYS = ('invoked', 'five_hour', 'seven_day')


def enabled():
    return (os.getenv('PW_PROBE_MODE') == 'scheduled-synthetic'
            and os.getenv('PW_PROBE_CLOUD_STATUSLINE') == '1')


def marker_path(root, session):
    if not isinstance(session, str) or not session:
        raise ValueError('Missing session identifier')
    directory = Path(root) / '.pw-probe'
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.is_symlink() or not directory.is_dir():
        raise OSError('Unsafe diagnostic directory')
    return directory / ('meter-' + hashlib.sha256(session.encode()).hexdigest() + '.flags')


def record_callback(root, payload):
    """Called only by the configured statusline, not by the model or a tool."""
    if not enabled():
        return False
    try:
        path = marker_path(root, payload.get('session_id'))
        limits = extract_limits(payload)
        flags = {'invoked': True}
        for window in KEYS[1:]:
            flags[window] = {'used_percentage', 'resets_at'} <= set(limits.get(window, {}))
        # A unique private temporary file prevents readers seeing partial JSON.
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                         dir=path.parent, delete=False) as stream:
            tmp = Path(stream.name)
            try:
                json.dump(flags, stream)
                stream.flush()
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
        return True
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def observe(root, session):
    """Snapshot callback evidence for this session; absence is inconclusive."""
    absent = dict.fromkeys(KEYS, False)
    try:
        path = marker_path(root, session)
        if path.is_symlink():
            return absent
        with path.open(encoding='utf-8') as stream:
            flags = json.loads(stream.read(256))
        if (not isinstance(flags, dict) or set(flags) != set(KEYS)
                or any(type(v) is not bool for v in flags.values())
                or not flags['invoked']):
            return absent
        return flags
    except (OSError, ValueError, TypeError):
        return absent
