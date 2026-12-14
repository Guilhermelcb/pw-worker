#!/usr/bin/env python3
"""Opt-in synthetic scheduled cloud probe. No task claiming, provider credentials or prompts.

The only egress is a bounded aggregate batch to the operator-configured HTTPS hub.
Anthropic's host-scoped network secret supplies the probe-only authorization header.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
from uuid import uuid4
from telemetry import extract, main as manual_main

ROOT = Path(__file__).resolve().parents[1]
EVENTS = {'SessionStart','PreToolUse','PostToolUse','PostToolUseFailure','Stop','StopFailure','Interrupt','SessionEnd'}
MANUAL_EVENTS = {'SessionStart','PostToolUse','Stop','SessionEnd'}
MAX_EVENTS = 32
ALLOWED = {"python3 -c 'print(sum(range(1, 1001)))'",
           "python3 -c 'print(sum(i*i for i in range(1, 1001)))'"}
FIELDS = ('counts','unique_messages','missing_records','parse_errors','main_transcript_usable')


def destination():
    url = os.getenv('PW_PROBE_HUB_URL', '')
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or
            parsed.path not in ('', '/') or parsed.query or parsed.fragment or parsed.port not in (None,443)):
            return None
    except ValueError:
        return None
    return url.rstrip('/')


def delivery_error(reason):
    # Only fixed messages or numeric HTTP/curl codes. Never print a response body,
    # URL, headers, environment, token, command output or exception text.
    print('PW probe delivery: ' + reason, file=sys.stderr)
    return False


def send(state):
    url = destination()
    if not url:
        return delivery_error('invalid or missing HTTPS destination')
    body = json.dumps({'events':state['events']}, allow_nan=False).encode()
    try:
        result = subprocess.run(['curl','--disable','--silent','--show-error','--fail',
            '--max-time','4','--proto','=https','--request','POST',
            '--write-out','\\n%{http_code}',
            '--header','Content-Type: application/json','--data-binary','@-',
            f"{url}/v1/probe/runs/{state['run_id']}/events"], input=body,
            capture_output=True, timeout=6, check=False)
    except subprocess.TimeoutExpired:
        return delivery_error('transport timed out')
    except OSError:
        return delivery_error('curl unavailable or could not execute')
    raw, separator, status = result.stdout.rpartition(b'\\n')
    http = int(status) if separator and len(status)==3 and status.isdigit() else None
    if http is not None and 300 <= http <= 599:
        return delivery_error(f'HTTP {http}')
    if result.returncode != 0:
        return delivery_error(f'curl exit {result.returncode}')
    if http is None or not 200 <= http <= 299:
        return delivery_error('missing or unexpected HTTP status')
    try:
        response = json.loads(raw)
    except (ValueError, UnicodeError):
        return delivery_error('invalid acknowledgment JSON')
    if not isinstance(response,dict):
        return delivery_error('invalid acknowledgment shape')
    acknowledged = response.get('acknowledged')
    if type(acknowledged) is not int or acknowledged != len(state['events']):
        return delivery_error('acknowledgment count mismatch')
    return True


def allow_tool(payload):
    return payload.get('tool_name') == 'Bash' and isinstance(payload.get('tool_input'),dict) and payload['tool_input'].get('command') in ALLOWED


def snapshot(payload):
    event = payload['hook_event_name']
    record = {'event':event,'transcript_accessible':False}
    if event == 'PreToolUse': record['blocked'] = not allow_tool(payload)
    path = payload.get('transcript_path')
    if isinstance(path,str):
        try:
            measured = extract(path)
            record.update({k:measured[k] for k in FIELDS})
            record['transcript_accessible'] = True
        except (OSError, UnicodeError, ValueError, TypeError):
            pass
    return record


def atomic_save(path, state):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state,allow_nan=False),encoding='utf-8')
    tmp.replace(path)


def scheduled(payload, root=ROOT):
    event = payload.get('hook_event_name')
    if event not in EVENTS: return 0
    session = payload.get('session_id')
    if not isinstance(session,str) or not session:
        print('PW probe: missing session identifier; no telemetry sent.',file=sys.stderr)
        return 2 if event=='PreToolUse' else 0
    # Hash stays local, never transmitted. Each observed lifecycle gets a random probe UUID.
    local = hashlib.sha256(session.encode()).hexdigest()
    directory = root/'.pw-probe';directory.mkdir(mode=0o700,exist_ok=True)
    path = directory/(local+'.json')
    with (directory/(local+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            state=json.loads(path.read_text()) if path.exists() else None
            if event=='SessionStart' and (state is None or state['events'][-1]['event']=='SessionEnd'):
                state={'run_id':str(uuid4()),'events':[],'acknowledged':0}
            if state is None or (state['events'] and state['events'][-1]['event']=='SessionEnd') or len(state['events'])>=MAX_EVENTS:
                print('PW probe: absent/closed/overflowed lifecycle; no telemetry sent.',file=sys.stderr)
                return 2 if event=='PreToolUse' else 0
            record=snapshot(payload)
            from cloud_status import enabled, observe
            if enabled():
                record['statusline_observation'] = observe(root, session)
            state['events'].append(record)
            atomic_save(path,state)  # Preserve unsent data until another hook attempts the full prefix.
            delivered=send(state)
            if delivered:
                state['acknowledged']=len(state['events']);atomic_save(path,state)
            if not delivered:
                print('PW probe: aggregate batch not acknowledged.',file=sys.stderr)
            if event=='PreToolUse' and (record['blocked'] or not delivered):
                print('PW synthetic guard: tool denied. Do not retry this command; finish the test.',file=sys.stderr)
                return 2
            return 0
        except (OSError,ValueError,KeyError,TypeError,IndexError):
            print('PW probe: local state or telemetry unavailable.',file=sys.stderr)
            return 2 if event=='PreToolUse' else 0


def main():
    if os.getenv('PW_PROBE_MODE')!='scheduled-synthetic':
        # Preserve the existing manual probe for its original events.
        event = sys.argv[1] if len(sys.argv)>1 else ''
        if event in MANUAL_EVENTS:
            sys.argv[1:]=['hook'];manual_main()
        return 0
    try: payload=json.load(sys.stdin)
    except (OSError,ValueError): payload={}
    if not isinstance(payload,dict): payload={}
    expected=sys.argv[1] if len(sys.argv)>1 else ''
    if payload.get('hook_event_name')!=expected:
        return 2 if expected=='PreToolUse' else 0
    return scheduled(payload)

if __name__=='__main__': sys.exit(main())
