import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probe'))
from fixture_executor import FixtureExchange, ReplyLost, run_fixture, read_state, FIXTURE_INPUT


class Fake(FixtureExchange):
    def __init__(self,*,reservation=1000,loss=None,stop=False):
        self.calls=[]
        self.reservation=reservation
        self.loss=loss
        self.stop=stop
    def call(self,op,p):
        self.calls.append((op,p))
        if self.loss==op:
            self.loss=None
            raise ReplyLost()
        if op=='claim':
            return {'task':{'id':'12345678-1234-4234-8234-123456789abc',
                    'title':'Fabricated arithmetic data review','category':'data_validation',
                    'inputs':FIXTURE_INPUT,'estimated_units':self.reservation},
                    'lease_token':'x'*32,'expires_at':1000}
        if op=='usage':
            return {'accounting':'estimated','stop_recommended':self.stop,
                    'pending_usage_report':not p['final']}
        if op=='submit':
            return {'status':'submitted'}
        if op=='fail':
            return {'status':'queued'}
        raise AssertionError(op)


def directory(tmp_path):
    p=tmp_path/'private'
    p.mkdir(mode=0o700)
    return p


@pytest.mark.parametrize('provider',['claude','gpt'])
def test_full_fixture_and_no_duplicate_execution(tmp_path,provider):
    p=directory(tmp_path); api=Fake()
    result=run_fixture(api,p,provider,lambda:100)
    assert result['phase']=='done' and result['fixture_units']==750
    assert result['fixture_steps_completed']==3
    assert result['provider_calls']==0
    n=len(api.calls)
    assert run_fixture(api,p,provider,lambda:100)['phase']=='done'
    assert len(api.calls)==n


@pytest.mark.parametrize('loss',['claim','usage','submit'])
def test_replay_or_reconcile(tmp_path,loss):
    p=directory(tmp_path); api=Fake(loss=loss)
    first=run_fixture(api,p,'claude',lambda:100)
    assert first['phase']=={'claim':'claim_pending','usage':'checkpoint_pending','submit':'result_pending'}[loss]
    second=run_fixture(api,p,'claude',lambda:100)
    assert second['phase']==('reconciliation_required' if loss=='claim' else 'done')
    assert sum(op=='claim' for op,_ in api.calls)==1
    if loss=='usage':
        counts=[q['counts'][0]['input'] for op,q in api.calls if op=='usage']
        assert counts[:2]==[250,250]


@pytest.mark.parametrize('kind',['reservation','server','interrupt','missing','expired'])
def test_stop_paths(tmp_path,kind):
    p=directory(tmp_path)
    api=Fake(reservation=500 if kind=='reservation' else 1000,stop=kind=='server')
    result=run_fixture(api,p,'gpt',lambda:1001 if kind=='expired' else 100,
                       interrupt_at=1 if kind=='interrupt' else None,
                       missing_at=1 if kind=='missing' else None)
    assert result['reason']=={'reservation':'reservation_would_be_exceeded','server':'server_stop',
        'interrupt':'interrupted','missing':'missing_measurement','expired':'lease_expired'}[kind]
    assert not any(op=='submit' for op,_ in api.calls)
    assert result['phase']==('reconciliation_required' if kind in ('missing','expired') else 'done')
    if kind in ('missing','expired'):
        assert not any(op=='usage' and q['final'] for op,q in api.calls)
