import asyncio
import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probe'))
from private_meter import common_record, save_private, read_private, pair, from_claude
from codex_diagnostic import inspect
from test_codex_diagnostic import FakeRpc


def sample(provider='gpt',t=100,p=10,r=1000):
    return common_record(provider,t,{'five_hour':{'used_percentage':p,'resets_at':r},
                                    'seven_day':{'used_percentage':20,'resets_at':2000}})


def test_private_snapshot_no_overwrite_or_raw_fields(tmp_path):
    directory=tmp_path/'private'
    directory.mkdir(mode=0o700)
    p=directory/'reading.json'
    data={**sample(),'secret':'not saved'}
    save_private(p,data)
    assert p.stat().st_mode&0o777==0o600
    assert json.loads(read_private(p))==sample()
    with pytest.raises(OSError):
        save_private(p,sample())
    symlink=directory/'link'
    symlink.symlink_to(p)
    with pytest.raises(OSError):
        read_private(symlink)
    p.chmod(0o644)
    with pytest.raises(OSError):
        read_private(p)


def test_pair_isolation_reset_and_saturation():
    a=sample()
    b=sample(t=110,p=12)
    assert pair(a,b)['windows']['five_hour']['status']=='same_account_or_isolation_unconfirmed'
    r=pair(a,b,isolated=True)
    assert r['windows']['five_hour']['delta_pp']==2
    assert r['windows']['seven_day']['status']=='meter_unchanged'
    assert pair(a,sample(t=110,p=12,r=2000),isolated=True)['windows']['five_hour']['status']=='reset_or_decrease'
    assert pair(a,sample(t=110,p=100),isolated=True)['windows']['five_hour']['status']=='meter_saturated'
    assert pair(a,sample(provider='claude',t=110,p=12),isolated=True)['windows']['five_hour']['status']=='provider_changed'


def test_claude_record_and_codex_capture():
    raw={**sample('claude'),'event':'statusline','model':'claude-opus','secret':'hidden'}
    assert from_claude(raw)==sample('claude')
    summary,record=asyncio.run(inspect(FakeRpc('chatgpt'),capture=True))
    assert summary['five_hour']['percentage_available']
    assert record['provider']=='gpt'
    assert record['rate_limits']['five_hour']=={'used_percentage':10,'resets_at':1000}
    assert 'private' not in json.dumps(record)
    assert not summary['inference_started']
