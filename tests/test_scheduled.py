import json, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probe'))
import scheduled

def payload(event,command=None,session='test-session'):
    p={'hook_event_name':event,'session_id':session}
    if command is not None:p.update(tool_name='Bash',tool_input={'command':command})
    return p

def state(root):
    return json.loads(next((root/'.pw-probe').glob('*.json')).read_text())

def test_gate_and_retry(tmp_path,monkeypatch):
    attempts=[]
    def send(s):
        attempts.append(json.loads(json.dumps(s)));return len(attempts)>1
    monkeypatch.setattr(scheduled,'send',send)
    assert scheduled.scheduled(payload('SessionStart'),tmp_path)==0
    assert state(tmp_path)['acknowledged']==0
    command="python3 -c 'print(sum(range(1, 1001)))'"
    assert scheduled.scheduled(payload('PreToolUse',command),tmp_path)==0
    assert len(attempts[-1]['events'])==2 and state(tmp_path)['acknowledged']==2
    assert scheduled.scheduled(payload('PreToolUse',"printf 'PW_PROBE_BLOCK_SENTINEL\\n'"),tmp_path)==2
    assert attempts[-1]['events'][-1]['blocked']
    assert 'test-session' not in json.dumps(attempts) and 'PW_PROBE_BLOCK_SENTINEL' not in json.dumps(attempts)
    assert scheduled.scheduled(payload('SessionEnd'),tmp_path)==0
    assert state(tmp_path)['events'][-1]['event']=='SessionEnd'
    rid=state(tmp_path)['run_id']
    assert scheduled.scheduled(payload('SessionStart'),tmp_path)==0
    assert state(tmp_path)['run_id']!=rid

def test_fail_closed(tmp_path,monkeypatch):
    monkeypatch.setattr(scheduled,'send',lambda _:False)
    command="python3 -c 'print(sum(range(1, 1001)))'"
    assert scheduled.scheduled(payload('PreToolUse',command),tmp_path)==2
    assert scheduled.scheduled(payload('SessionStart'),tmp_path)==0
    assert scheduled.scheduled(payload('PreToolUse',command),tmp_path)==2
    assert not scheduled.allow_tool({'tool_name':'Agent','tool_input':{'command':command}})

def test_snapshot_and_https_validation(tmp_path,monkeypatch):
    p=tmp_path/'transcript.jsonl'
    p.write_text(json.dumps({'type':'assistant','message':{'id':'m1','model':'claude-opus-4-5','usage':{'input_tokens':5,'output_tokens':10,'cache_read_input_tokens':3,'cache_creation_input_tokens':1},'content':'private'}})+'\n')
    result=scheduled.snapshot({**payload('Stop'),'transcript_path':str(p)})
    assert result['main_transcript_usable'] and result['counts'][0]['output']==10
    assert 'private' not in json.dumps(result) and str(p) not in json.dumps(result)
    for bad in ('http://example.com','https://user@example.com','https://example.com/path','https://example.com?x=y','https://example.com:444'):
        monkeypatch.setenv('PW_PROBE_HUB_URL',bad);assert scheduled.destination() is None
    monkeypatch.setenv('PW_PROBE_HUB_URL','https://example.com/');assert scheduled.destination()=='https://example.com'

def test_send_minimal_payload(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv('PW_PROBE_HUB_URL','https://hub.example')
    recorded={}
    def run(args,**kwargs):
        recorded.update(args=args,body=json.loads(kwargs['input']))
        return SimpleNamespace(returncode=0,stdout=b'{"acknowledged":1}\n200')
    monkeypatch.setattr(scheduled.subprocess,'run',run)
    s={'run_id':'random-id','events':[{'event':'SessionStart','transcript_accessible':False}],'acknowledged':0}
    assert scheduled.send(s)
    assert recorded['args'][recorded['args'].index('--write-out')+1]=='\\n%{http_code}'
    assert recorded['body']=={'events':s['events']}
    assert recorded['args'][-1]=='https://hub.example/v1/probe/runs/random-id/events'
    assert '--location' not in recorded['args'] and 'Authorization' not in ' '.join(recorded['args'])


def test_delivery_error_diagnostics_are_redacted(monkeypatch,capsys):
    from types import SimpleNamespace
    monkeypatch.setenv('PW_PROBE_HUB_URL','https://hub.example')
    state={'run_id':'random-id','events':[{'event':'SessionStart','transcript_accessible':False}]}
    cases=[
        (22,b'\n401','HTTP 401'),
        (22,b'\n422','HTTP 422'),
        (22,b'\n409','HTTP 409'),
        (22,b'\n503','HTTP 503'),
        (0,b'secret response\n302','HTTP 302'),
        (6,b'\n000','curl exit 6'),
        (28,b'\n000','curl exit 28'),
        (60,b'\n000','curl exit 60'),
        (0,b'private body\n200','invalid acknowledgment JSON'),
        (0,b'[]\n200','invalid acknowledgment shape'),
        (0,b'{"acknowledged":true}\n200','acknowledgment count mismatch'),
        (0,b'{"acknowledged":0}\n200','acknowledgment count mismatch'),
        (0,b'{"acknowledged":1}','missing or unexpected HTTP status'),
    ]
    for code,out,expected in cases:
        monkeypatch.setattr(scheduled.subprocess,'run',lambda *a,**kw:
            SimpleNamespace(returncode=code,stdout=out,stderr=b'private stderr token'))
        assert not scheduled.send(state)
        err=capsys.readouterr().err
        assert expected in err
        assert 'private' not in err and 'secret' not in err and 'hub.example' not in err


def test_delivery_exception_and_invalid_destination(monkeypatch,capsys):
    from subprocess import TimeoutExpired
    state={'run_id':'random-id','events':[]}
    monkeypatch.delenv('PW_PROBE_HUB_URL',raising=False)
    assert not scheduled.send(state)
    assert 'invalid or missing HTTPS destination' in capsys.readouterr().err
    monkeypatch.setenv('PW_PROBE_HUB_URL','https://hub.example')
    def timeout(*a,**kw):
        raise TimeoutExpired(['private command'],6)
    monkeypatch.setattr(scheduled.subprocess,'run',timeout)
    assert not scheduled.send(state)
    assert capsys.readouterr().err.strip()=='PW probe delivery: transport timed out'
    def unavailable(*a,**kw):
        raise OSError('private path')
    monkeypatch.setattr(scheduled.subprocess,'run',unavailable)
    assert not scheduled.send(state)
    assert capsys.readouterr().err.strip()=='PW probe delivery: curl unavailable or could not execute'


def test_real_curl_writeout_framing(tmp_path):
    # Actual curl formatting against a local file; no network or provider calls.
    import shutil
    import subprocess
    import pytest
    curl=shutil.which('curl')
    if not curl:
        pytest.skip('curl unavailable')
    fixture=tmp_path/'response.json'
    fixture.write_bytes(b'{"acknowledged":1}')
    result=subprocess.run([curl,'--disable','--silent','--show-error',
                           '--proto','=file','--write-out','\\n%{http_code}',
                           fixture.as_uri()],capture_output=True,check=True,timeout=5)
    body,sep,status=result.stdout.rpartition(b'\n')
    assert sep==b'\n' and status==b'000'
    assert json.loads(body)=={'acknowledged':1}
