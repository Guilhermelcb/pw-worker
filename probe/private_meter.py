"""Private common meter records; explicitly selected owner-local files only."""
import argparse
import json
import os
import stat
import sys
from pathlib import Path
from status_meter import extract_limits

MAX_BYTES=256*1024
WINDOWS=('five_hour','seven_day')


def timestamp(value):
    return type(value) in (int,float) and 0<value<=253402300799


def common_record(provider,observed_at,rate_limits):
    if provider not in ('claude','gpt') or not timestamp(observed_at):
        raise ValueError('Invalid meter observation')
    return {'provider':provider,'observed_at':observed_at,
            'rate_limits':extract_limits({'rate_limits':rate_limits})}


def save_private(path,record):
    # Reduce even internal caller input to the common schema. No raw RPC or IDs.
    data=common_record(record.get('provider'),record.get('observed_at'),record.get('rate_limits'))
    target=Path(path).expanduser()
    parent=target.parent
    info=parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode&0o077 or info.st_uid!=os.getuid():
        raise OSError('Use a private directory owned by you (mode 0700)')
    raw=(json.dumps(data,allow_nan=False,indent=2)+'\n').encode()
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def read_private(path):
    fd=os.open(Path(path).expanduser(),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode&0o077 or info.st_uid!=os.getuid() or info.st_nlink!=1:
            raise OSError('Private regular owner-only input required')
        raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            raise ValueError('Meter input too large')
        return raw.decode('utf-8')


def from_claude(record):
    if not isinstance(record,dict) or record.get('event')!='statusline':
        raise ValueError('Select a local Claude statusline observation')
    return common_record('claude',record.get('observed_at'),record.get('rate_limits'))


def from_codex(windows,observed_at):
    values={}
    for name,window in windows.items():
        values[name]={'used_percentage':window.get('usedPercent'),'resets_at':window.get('resetsAt')}
    return common_record('gpt',observed_at,values)


def pair(before,after,*,isolated=False):
    b=common_record(before.get('provider'),before.get('observed_at'),before.get('rate_limits'))
    a=common_record(after.get('provider'),after.get('observed_at'),after.get('rate_limits'))
    result={}
    for name in WINDOWS:
        x=b['rate_limits'].get(name,{})
        y=a['rate_limits'].get(name,{})
        delta=None
        if b['provider']!=a['provider']:
            status='provider_changed'
        elif b['observed_at']>=a['observed_at']:
            status='invalid_observation_order'
        elif 'used_percentage' not in x or 'used_percentage' not in y:
            status='reading_unavailable'
        elif 'resets_at' not in x or 'resets_at' not in y:
            status='reset_boundary_unknown'
        elif x['resets_at']!=y['resets_at'] or a['observed_at']>=x['resets_at'] or y['used_percentage']<x['used_percentage']:
            status='reset_or_decrease'
        elif isolated is not True:
            status='same_account_or_isolation_unconfirmed'
        elif y['used_percentage']>=100:
            status='meter_saturated'
        else:
            delta=round(y['used_percentage']-x['used_percentage'],8)
            status='positive_observation_only' if delta>0 else 'meter_unchanged'
        result[name]={'status':status,'delta_pp':delta}
    return {'windows':result,'provider_quota_calibrated':False,'accounting_complete':False,
            'note':'Explicit owner-selected observations; update lag, precision and task attribution remain unverified.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    c=sub.add_parser('claude')
    c.add_argument('log',type=Path)
    c.add_argument('--line',type=int,required=True)
    c.add_argument('--output',type=Path,required=True)
    c.add_argument('--confirm-own-account',action='store_true',required=True)
    m=sub.add_parser('pair')
    m.add_argument('before',type=Path)
    m.add_argument('after',type=Path)
    m.add_argument('--confirm-same-account-and-isolated',action='store_true')
    args=p.parse_args()
    try:
        if args.command=='claude':
            lines=read_private(args.log).splitlines()
            if not 1<=args.line<=len(lines):
                raise ValueError('Choose an existing line')
            data=from_claude(json.loads(lines[args.line-1]))
            save_private(args.output,data)
            print(json.dumps({'status':'private_snapshot_saved','provider':'claude',
                              'provider_quota_calibrated':False}))
        else:
            print(json.dumps(pair(json.loads(read_private(args.before)),json.loads(read_private(args.after)),
                isolated=args.confirm_same_account_and_isolated),indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError):
        print('PW private meter: invalid input, existing output or unsafe file permissions.',file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
