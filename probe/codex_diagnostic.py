"""One-shot owner-local Codex capability diagnostic. No inference or Hub requests."""
import argparse
import asyncio
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from private_meter import from_codex, save_private

MAX_LINE=1024*1024
MAX_MESSAGES=100
TIMEOUT=20


class ProbeError(Exception):
    pass


def limit_windows(result):
    if not isinstance(result,dict):
        raise ProbeError('invalid_rate_limit_response')
    buckets=result.get('rateLimitsByLimitId')
    if isinstance(buckets,dict) and buckets:
        snapshot=buckets.get('codex')
        if not isinstance(snapshot,dict):
            raise ProbeError('default_codex_bucket_unavailable')
    else:
        snapshot=result.get('rateLimits')
    if not isinstance(snapshot,dict):
        raise ProbeError('rate_limits_unavailable')
    if snapshot.get('limitId') not in (None,'codex'):
        raise ProbeError('unexpected_limit_bucket')
    windows={}
    for key in ('primary','secondary'):
        value=snapshot.get(key)
        if not isinstance(value,dict):
            continue
        duration=value.get('windowDurationMins')
        if type(duration) is not int or duration not in (300,10080):
            continue
        name='five_hour' if duration==300 else 'seven_day'
        if name in windows:
            raise ProbeError('ambiguous_window')
        windows[name]=value
    return windows


def summarize_limits(result, now=None):
    now=time.time() if now is None else now
    windows={}
    for name,value in limit_windows(result).items():
        percent=value.get('usedPercent')
        reset=value.get('resetsAt')
        valid_percent=type(percent) is int and 0<=percent<=100
        valid_reset=type(reset) is int and 0<reset<=253402300799
        windows[name]={'percentage_available':valid_percent,'reset_available':valid_reset,
                       'reset_future':valid_reset and reset>now}
    absent={'percentage_available':False,'reset_available':False,'reset_future':False}
    return {'status':'observed','five_hour':windows.get('five_hour',absent),
            'seven_day':windows.get('seven_day',absent),
            'ordinary_usage_permission':{True:'allowed',False:'denied'}.get(
                result.get('ordinaryUsageAllowed'),'unknown') if type(result.get('ordinaryUsageAllowed')) is bool else 'unknown',
            'provider_quota_calibrated':False,'inference_started':False}


class Rpc:
    def __init__(self,process):
        self.process=process
        self.remaining=MAX_MESSAGES

    async def send(self,method,params=None,request_id=None):
        request={'method':method}
        if params is not None:
            request['params']=params
        if request_id is not None:
            request['id']=request_id
        self.process.stdin.write((json.dumps(request)+'\n').encode())
        await self.process.stdin.drain()

    async def read(self,request_id):
        while self.remaining>0:
            self.remaining-=1
            try:
                line=await self.process.stdout.readline()
                if not line or len(line)>MAX_LINE:
                    raise ProbeError('server_closed_or_oversized_response')
                obj=json.loads(line)
            except (ValueError,UnicodeError,RecursionError):
                raise ProbeError('invalid_protocol_response') from None
            if not isinstance(obj,dict):
                raise ProbeError('invalid_protocol_response')
            # Never approve server-initiated requests or interactive authentication.
            if 'method' in obj and 'id' in obj:
                raise ProbeError('unexpected_server_request')
            if obj.get('id')!=request_id:
                continue
            if 'error' in obj:
                error=obj['error']
                code=error.get('code') if isinstance(error,dict) else None
                raise ProbeError('method_unsupported' if code==-32601 else 'rpc_rejected')
            if not isinstance(obj.get('result'),dict):
                raise ProbeError('invalid_rpc_result')
            return obj['result']
        raise ProbeError('too_many_protocol_messages')

    async def call(self,method,params,request_id):
        await self.send(method,params,request_id)
        return await self.read(request_id)


async def inspect(rpc, *, capture=False):
    await rpc.call('initialize',{'clientInfo':{'name':'pw-local-diagnostic',
                   'title':'PW local diagnostic','version':'0.1.0'}},1)
    await rpc.send('initialized',{})
    account=await rpc.call('account/read',{'refreshToken':False},2)
    identity=account.get('account')
    if not isinstance(identity,dict) or identity.get('type')!='chatgpt':
        raise ProbeError('chatgpt_login_not_confirmed')
    result=await rpc.call('account/rateLimits/read',{},3)
    now=time.time()
    summary=summarize_limits(result,now)
    if capture:
        # Preserve only the integer readings accepted by the public capability check.
        windows=limit_windows(result)
        filtered={name:{'usedPercent':value.get('usedPercent') if summary[name]['percentage_available'] else None,
                        'resetsAt':value.get('resetsAt') if summary[name]['reset_available'] else None}
                  for name,value in windows.items()}
        return summary,from_codex(filtered,now)
    return summary


async def run(binary, *, capture=False):
    # The installed first-party CLI manages its own credentials. No credential file
    # reads, overrides, exports, login methods, thread/turn methods or paid actions.
    with tempfile.TemporaryDirectory(prefix='pw-codex-meter-') as cwd:
        process=await asyncio.create_subprocess_exec(binary,'app-server','--listen','stdio://',
            cwd=cwd,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,limit=MAX_LINE)
        try:
            return await asyncio.wait_for(inspect(Rpc(process),capture=capture),TIMEOUT)
        finally:
            if process.stdin:
                process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(),2)
            except asyncio.TimeoutError:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()


def audit_exec(text):
    """Read an explicitly selected single-run synthetic codex exec --json capture."""
    complete=failed=errors=0
    totals=None
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            row=json.loads(line)
        except ValueError:
            errors+=1
            continue
        if not isinstance(row,dict):
            errors+=1
            continue
        event=row.get('type')
        if event in ('turn.failed','error'):
            failed+=1
        elif event=='turn.completed':
            complete+=1
            usage=row.get('usage')
            if not isinstance(usage,dict):
                errors+=1
                continue
            keys=('input_tokens','cached_input_tokens','output_tokens')
            if any(type(usage.get(k)) is not int or not 0<=usage[k]<=100000000 for k in keys):
                errors+=1
                continue
            if usage['cached_input_tokens']>usage['input_tokens']:
                errors+=1
                continue
            totals={k:usage[k] for k in keys}
    usable=complete==1 and failed==0 and errors==0 and totals is not None
    return {'completed_turns':complete,'failure_events':failed,'invalid_records':errors,
            'single_turn_usage_usable':usable,'usage':totals if usable else None,
            'accounting_complete':False,'provider_quota_calibrated':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    live=sub.add_parser('meter')
    live.add_argument('--confirm-own-account',action='store_true',required=True)
    live.add_argument('--save-private',type=Path,help='Optional new file in an owner-only directory')
    offline=sub.add_parser('exec-report')
    offline.add_argument('file',type=Path)
    offline.add_argument('--confirm-synthetic',action='store_true',required=True)
    args=p.parse_args()
    try:
        if args.command=='meter':
            if not sys.stdin.isatty():
                raise ProbeError('interactive_owner_terminal_required')
            binary=shutil.which('codex')
            if not binary:
                raise ProbeError('codex_cli_unavailable')
            if args.save_private is None:
                result=asyncio.run(run(binary))
            else:
                result,snapshot=asyncio.run(run(binary,capture=True))
                save_private(args.save_private,snapshot)
                result['private_snapshot_saved']=True
        else:
            with args.file.open('rb') as stream:
                data=stream.read(8*MAX_LINE+1)
            if len(data)>8*MAX_LINE:
                raise ProbeError('capture_too_large')
            result=audit_exec(data.decode('utf-8'))
        print(json.dumps(result,indent=2,allow_nan=False))
        return 0
    except ProbeError as exc:
        print(json.dumps({'status':str(exc),'provider_quota_calibrated':False}))
    except (OSError,ValueError,TypeError,asyncio.TimeoutError,RecursionError):
        print(json.dumps({'status':'local_probe_unavailable','provider_quota_calibrated':False}))
    return 1


if __name__=='__main__':
    sys.exit(main())
