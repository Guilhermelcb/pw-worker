import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'probe'))
from cloud_status import enabled, observe, record_callback, marker_path
import scheduled


def opt_in(monkeypatch):
    monkeypatch.setenv('PW_PROBE_MODE','scheduled-synthetic')
    monkeypatch.setenv('PW_PROBE_CLOUD_STATUSLINE','1')


def sample(session='private-session'):
    return {'session_id':session, 'transcript_path':'/private',
            'rate_limits':{'five_hour':{'used_percentage':12.5,'resets_at':2000000000},
                           'seven_day':{'used_percentage':33,'resets_at':2000000001}}}


def test_opt_in_and_session_isolation(tmp_path, monkeypatch):
    monkeypatch.delenv('PW_PROBE_CLOUD_STATUSLINE',raising=False)
    assert not enabled()
    assert not record_callback(tmp_path,sample())
    assert not (tmp_path/'.pw-probe').exists()
    opt_in(monkeypatch)
    assert observe(tmp_path,'private-session')=={'invoked':False,'five_hour':False,'seven_day':False}
    assert record_callback(tmp_path,sample())
    flags=observe(tmp_path,'private-session')
    assert flags=={'invoked':True,'five_hour':True,'seven_day':True}
    assert not observe(tmp_path,'another-session')['invoked']
    path=marker_path(tmp_path,'private-session')
    assert 'private-session' not in path.name
    data=path.read_text()
    assert json.loads(data)==flags
    assert '12.5' not in data and '2000000000' not in data and '/private' not in data


def test_partial_and_bad_payload(tmp_path, monkeypatch):
    opt_in(monkeypatch)
    assert record_callback(tmp_path,{'session_id':'s','rate_limits':{'five_hour':{'used_percentage':0}}})
    assert observe(tmp_path,'s')=={'invoked':True,'five_hour':False,'seven_day':False}
    assert not record_callback(tmp_path,{'rate_limits':{}})
    marker_path(tmp_path,'s').write_text('{"invoked":1,"five_hour":true,"seven_day":true}')
    assert not observe(tmp_path,'s')['invoked']


def test_hook_reports_only_flags_and_preserves_legacy(tmp_path, monkeypatch):
    batches=[]
    def send(state):
        batches.append(json.loads(json.dumps(state)))
        return True
    monkeypatch.setattr(scheduled,'send',send)
    monkeypatch.delenv('PW_PROBE_CLOUD_STATUSLINE',raising=False)
    start={'hook_event_name':'SessionStart','session_id':'legacy'}
    assert scheduled.scheduled(start,tmp_path)==0
    assert 'statusline_observation' not in batches[-1]['events'][0]
    opt_in(monkeypatch)
    start={'hook_event_name':'SessionStart','session_id':'private-session'}
    assert scheduled.scheduled(start,tmp_path)==0
    assert not batches[-1]['events'][0]['statusline_observation']['invoked']
    assert record_callback(tmp_path,sample())
    stop={'hook_event_name':'Stop','session_id':'private-session'}
    assert scheduled.scheduled(stop,tmp_path)==0
    assert batches[-1]['events'][-1]['statusline_observation']=={
        'invoked':True,'five_hour':True,'seven_day':True}
    assert '12.5' not in json.dumps(batches) and 'private-session' not in json.dumps(batches)


def test_statusline_entrypoint(tmp_path,monkeypatch):
    import os
    import shutil
    import subprocess
    source=Path(__file__).resolve().parents[1]/'probe'
    dest=tmp_path/'probe'
    dest.mkdir()
    for name in ('telemetry.py','status_meter.py','cloud_status.py'):
        shutil.copyfile(source/name,dest/name)
    env=dict(os.environ,PW_PROBE_MODE='scheduled-synthetic',PW_PROBE_CLOUD_STATUSLINE='1')
    r=subprocess.run([sys.executable,str(dest/'telemetry.py'),'statusline'],
                     input=json.dumps(sample()),text=True,capture_output=True,env=env,check=True)
    assert observe(tmp_path,'private-session')['five_hour']
    assert '12.5' not in r.stdout and '33%' not in r.stdout
    assert not (tmp_path/'.pw-probe'/'statusline.jsonl').exists()
