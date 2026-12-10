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
        return SimpleNamespace(returncode=0,stdout=b'{"acknowledged":1}')
    monkeypatch.setattr(scheduled.subprocess,'run',run)
    s={'run_id':'random-id','events':[{'event':'SessionStart','transcript_accessible':False}],'acknowledged':0}
    assert scheduled.send(s)
    assert recorded['body']=={'events':s['events']}
    assert recorded['args'][-1]=='https://hub.example/v1/probe/runs/random-id/events'
    assert '--location' not in recorded['args'] and 'Authorization' not in ' '.join(recorded['args'])
