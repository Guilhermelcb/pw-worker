"""Deterministic execution rehearsal. No provider, network, subprocess or arbitrary task execution."""
import fcntl
import json
import os
import stat
from pathlib import Path
from uuid import UUID

MODELS={'claude':'claude-sonnet','gpt':'gpt-standard'}
FIXTURE_INPUT={'records':[{'id':'synthetic-1','value':3}]}
FIXTURE_RESULT={'id':'synthetic-1','status':'pass'}
STEPS=(250,250,250)
MAX_BYTES=16384


class ReplyLost(Exception):
    """Fabricated response loss after an in-process API call."""


class ContractError(Exception):
    pass


class FixtureExchange:
    """In-memory fixture boundary. Concrete test implementation lives in Hub tests."""
    def call(self, operation, payload):
        raise NotImplementedError


def read_state(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077 or info.st_uid!=os.getuid() or info.st_nlink!=1:
            raise ContractError('unsafe_fixture_journal')
        raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ContractError('oversized_fixture_journal')
    return json.loads(raw)


def save_state(path,state):
    raw=json.dumps(state,allow_nan=False,separators=(',',':')).encode()
    if len(raw)>MAX_BYTES:
        raise ContractError('oversized_fixture_journal')
    # A leftover temporary file is deliberately not reused. Operator review required.
    temporary=path.with_name(path.name+'.next')
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary,path)
        directory=os.open(path.parent,os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def public(state):
    return {'phase':state['phase'],'reason':state.get('reason'),
            'fixture_steps_completed':state.get('index',0),
            'fixture_units':state.get('units',0),'provider_calls':0,
            'accounting_complete':False,'actual_execution_ready':False}


def run_fixture(exchange,directory,provider,clock,*,interrupt_at=None,missing_at=None):
    """Run or replay one fixed fabricated task. No generic runner or live transport."""
    if not isinstance(exchange,FixtureExchange) or provider not in MODELS:
        raise ContractError('fixture_exchange_and_provider_required')
    directory=Path(directory)
    info=directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode&0o077 or info.st_uid!=os.getuid():
        raise ContractError('private_fixture_directory_required')
    path=directory/'assignment.json'
    lock=os.open(directory/'assignment.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(lock,'rb+') as guard:
        info=os.fstat(guard.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077 or info.st_uid!=os.getuid() or info.st_nlink!=1:
            raise ContractError('unsafe_fixture_lock')
        try:
            fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return {'phase':'busy','provider_calls':0,'actual_execution_ready':False}
        if path.is_symlink():
            raise ContractError('unsafe_fixture_journal')
        if path.exists():
            state=read_state(path)
            if state.get('provider')!=provider:
                raise ContractError('fixture_provider_changed')
        else:
            state={'provider':provider,'phase':'claim_pending','index':0,'units':0}
            save_state(path,state)
            try:
                reply=exchange.call('claim',{})
            except (ReplyLost,ContractError):
                return public(state)  # Do not retry a claim with unknown outcome.
            if not isinstance(reply,dict):
                raise ContractError('invalid_claim_reply')
            task=reply.get('task')
            if task is None:
                state['phase']='no_assignment'
                save_state(path,state)
                return public(state)
            if (not isinstance(task,dict) or task.get('title')!='Fabricated arithmetic data review'
                or task.get('category')!='data_validation' or task.get('inputs')!=FIXTURE_INPUT
                or type(task.get('estimated_units')) is not int or task['estimated_units']<=0):
                state['phase']='reconciliation_required'
                state['reason']='unexpected_fixture'
                save_state(path,state)
                return public(state)
            token=reply.get('lease_token')
            if not isinstance(token,str) or not 20<=len(token)<=100 or type(reply.get('expires_at')) is not int:
                raise ContractError('invalid_claim_reply')
            state.update(task_id=str(UUID(task['id'])),lease_token=token,
                         expires_at=reply['expires_at'],reservation=task['estimated_units'],phase='ready')
            save_state(path,state)
        if state['phase'] in ('claim_pending','fail_pending','running_step'):
            # Unknown side effect or interrupted execution: never automatically rerun it.
            state['phase']='reconciliation_required'
            state['reason']='uncertain_claim_failure_or_step'
            save_state(path,state)
            return public(state)
        if state['phase'] in ('done','no_assignment','reconciliation_required'):
            return public(state)
        if state['phase'] not in ('ready','checkpoint_pending','result_pending','final_pending'):
            raise ContractError('unknown_fixture_phase')
        def save():
            save_state(path,state)
        def request(operation,extra):
            return exchange.call(operation,{'task_id':state['task_id'],'lease_token':state['lease_token'],**extra})
        def usage(final):
            return request('usage',{'counts':[{'model':MODELS[provider],'input':state['units'],'output':0}],'final':final})
        def fail(reason,*,uncertain_usage=False):
            state.update(phase='fail_pending',reason=reason)
            save()
            try:
                reply=request('fail',{'reason':'Fabricated '+reason})
                if not isinstance(reply,dict) or reply.get('status') not in ('queued','failed'):
                    raise ContractError('invalid_failure_reply')
            except (ReplyLost,ContractError):
                return public(state)
            # A missing measurement must not be finalized as zero or as a known partial total.
            state['phase']='reconciliation_required' if uncertain_usage or not state['units'] else 'final_pending'
            save()
            return finish() if state['phase']=='final_pending' else public(state)
        def finish():
            try:
                if state['phase']=='result_pending':
                    r=request('submit',{'result':FIXTURE_RESULT})
                    if not isinstance(r,dict) or r.get('status') not in ('submitted','accepted','rejected'):
                        raise ContractError('invalid_submission_reply')
                    state['phase']='final_pending'
                    save()
                if state['phase']=='final_pending':
                    r=usage(True)
                    if not isinstance(r,dict) or r.get('pending_usage_report') is not False:
                        raise ContractError('final_usage_not_acknowledged')
                    state['phase']='done'
                    save()
            except (ReplyLost,ContractError):
                return public(state)
            return public(state)
        if state['phase'] in ('result_pending','final_pending'):
            return finish()
        while True:
            if state['phase']=='checkpoint_pending':
                try:
                    r=usage(False)
                    if (not isinstance(r,dict) or type(r.get('stop_recommended')) is not bool
                        or r.get('accounting')!='estimated'):
                        raise ContractError('missing_budget_signal')
                except (ReplyLost,ContractError):
                    return public(state)  # Replay same cumulative usage before any further step.
                if r['stop_recommended']:
                    return fail('server_stop')
                state['phase']='ready'
                save()
            if clock()>=state['expires_at']:
                state.update(phase='reconciliation_required',reason='lease_expired')
                save()
                return public(state)
            if state['index']==len(STEPS):
                state['phase']='result_pending'
                save()
                return finish()
            index=state['index']
            if interrupt_at==index:
                return fail('interrupted')
            if state['units']+STEPS[index]>state['reservation']:
                return fail('reservation_would_be_exceeded')
            state['phase']='running_step'
            save()
            # The only execution is a deterministic fictional counter increment.
            if missing_at==index:
                return fail('missing_measurement',uncertain_usage=True)
            state['units']+=STEPS[index]
            state['index']+=1
            state['phase']='checkpoint_pending'
            save()
