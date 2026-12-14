"""Offline diagnostics for explicitly selected, owner-controlled synthetic artifacts.

No network, provider calls, automatic file discovery, quota estimation or settlement.
"""
import argparse
import json
import sys
from pathlib import Path
from status_meter import extract_limits
from telemetry import FIELDS, family

MAX_BYTES = 8 * 1024 * 1024
MAX_SOURCES = 8
MODELS = {'claude-opus','claude-sonnet','claude-haiku'}


def read_bounded(path):
    with Path(path).open('rb') as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError('Diagnostic input exceeds size limit')
    return data.decode('utf-8')


def integer(value, maximum=100000000):
    return type(value) is int and 0 <= value <= maximum


def token_totals(counts):
    if not isinstance(counts,list) or len(counts)>3:
        raise ValueError('Invalid model counts')
    seen=set()
    totals=dict.fromkeys(FIELDS,0)
    for row in counts:
        if not isinstance(row,dict) or row.get('model') not in MODELS or row['model'] in seen:
            raise ValueError('Unknown or duplicate model')
        seen.add(row['model'])
        for k in FIELDS:
            if not integer(row.get(k)):
                raise ValueError('Incomplete or invalid token counts')
            totals[k]+=row[k]
    return totals


def report_audit(report):
    events=report.get('events') if isinstance(report,dict) else None
    if not isinstance(events,list) or not 1<=len(events)<=32:
        raise ValueError('Invalid synthetic aggregate history')
    latest=None
    previous={}
    previous_messages=0
    checkpoints=0
    for event in events:
        if not isinstance(event,dict):
            raise ValueError('Invalid event')
        if event.get('main_transcript_usable') is not True:
            continue
        counts=event.get('counts')
        totals=token_totals(counts)
        messages=event.get('unique_messages')
        if not integer(messages,100000) or messages<1 or not counts:
            raise ValueError('Invalid usable snapshot')
        by_model={row['model']:row for row in counts}
        if messages<previous_messages or any(m not in by_model or
                any(by_model[m][k]<old[k] for k in FIELDS) for m,old in previous.items()):
            raise ValueError('Cumulative counts decreased')
        previous=by_model
        previous_messages=messages
        latest=totals
        checkpoints+=1
    result={'usable_checkpoints':checkpoints,'last_event':events[-1].get('event')
            if events[-1].get('event') in {'SessionStart','PreToolUse','PostToolUse','PostToolUseFailure','Stop','StopFailure','Interrupt','SessionEnd'} else 'unknown',
            'accounting_complete':False,'provider_quota_calibrated':False,
            'scope':'main transcript only; context composition and billing unverified'}
    if latest is None:
        return {**result,'counts':None}
    raw=sum(latest.values())
    return {**result,'counts':latest,'raw_tokens':raw,
            'cache_share_percent':round(100*(latest['cache_read']+latest['cache_write'])/raw,4) if raw else None,
            'category_share_percent':{k:round(100*v/raw,4) if raw else None for k,v in latest.items()},
            'unique_messages':previous_messages}


def meter_pair(before,after,*,isolated=False):
    if not isinstance(before,dict) or not isinstance(after,dict):
        raise ValueError('Invalid meter observations')
    a,b=before.get('observed_at'),after.get('observed_at')
    def timestamp(v):
        return type(v) in (int,float) and 0<v<=253402300799
    result={}
    for window in ('five_hour','seven_day'):
        x=extract_limits(before).get(window,{})
        y=extract_limits(after).get(window,{})
        delta=None
        if not timestamp(a) or not timestamp(b) or a>=b:
            status='invalid_observation_order'
        elif before.get('model') not in MODELS or before.get('model')!=after.get('model'):
            status='model_unknown_or_changed'
        elif 'used_percentage' not in x or 'used_percentage' not in y:
            status='reading_unavailable'
        elif 'resets_at' not in x or 'resets_at' not in y:
            status='reset_boundary_unknown'
        elif x['resets_at']!=y['resets_at'] or b>=x['resets_at'] or y['used_percentage']<x['used_percentage']:
            status='reset_or_decrease'
        elif isolated is not True:
            status='concurrent_usage_unexcluded'
        else:
            delta=round(y['used_percentage']-x['used_percentage'],8)
            status='positive_observation_only' if delta>0 else 'meter_unchanged'
        result[window]={'status':status,'delta_pp':delta}
    return {'windows':result,'provider_quota_calibrated':False,
            'note':'User-selected observations; no inferred capacity or per-task charge.'}


def scope_audit(texts):
    """Synthetic fixture validation; not discovery of live subagent transcripts.

    Treat cross-source message IDs as potential overlap. Suppress combined totals
    when the same ID has conflicting model/usage, or a source is incomplete.
    """
    if not 1<=len(texts)<=MAX_SOURCES:
        raise ValueError('Select 1 to 8 synthetic transcript fixtures')
    combined={}
    overlap=set()
    conflicts=set()
    missing=errors=0
    sources=[]
    for index,text in enumerate(texts):
        local={}
        local_missing=local_errors=0
        for line in text.splitlines():
            if not line.strip():
                continue
            try:
                row=json.loads(line)
            except ValueError:
                local_errors+=1
                continue
            if not isinstance(row,dict):
                local_errors+=1
                continue
            if row.get('type')!='assistant':
                continue
            msg=row.get('message')
            if not isinstance(msg,dict):
                local_missing+=1
                continue
            mid=msg.get('id')
            model=family(msg.get('model'))
            usage=msg.get('usage')
            if not isinstance(mid,str) or not mid or model is None or not isinstance(usage,dict) or any(
                    not integer(usage.get(field)) for field in FIELDS.values()):
                local_missing+=1
                continue
            values={'model':model,**{k:usage[v] for k,v in FIELDS.items()}}
            old=local.get(mid)
            if old and old['model']!=model:
                conflicts.add(mid)
                local_errors+=1
                continue
            local[mid]={'model':model,**{k:max(values[k],old[k] if old else 0) for k in FIELDS}}
        for mid,value in local.items():
            if mid in combined:
                overlap.add(mid)
                if combined[mid]!=value:
                    conflicts.add(mid)
            else:
                combined[mid]=value
        missing+=local_missing
        errors+=local_errors
        sources.append({'source_index':index+1,'unique_messages':len(local),
                        'missing_records':local_missing,'parse_errors':local_errors})
    usable=bool(combined) and not(missing or errors or conflicts) and all(s['unique_messages'] for s in sources)
    totals={}
    if usable:
        for row in combined.values():
            bucket=totals.setdefault(row['model'],dict.fromkeys(FIELDS,0))
            for k in FIELDS:
                bucket[k]+=row[k]
    return {'sources':sources,'overlapping_message_ids':len(overlap),
            'conflicting_message_ids':len(conflicts),'fixture_totals_usable':usable,
            'deduplicated_counts':[{'model':m,**v} for m,v in sorted(totals.items())] if usable else None,
            'subagent_coverage':'unverified','accounting_complete':False,
            'note':'Fixture-level deduplication only; no provider IDs, paths or transcript text exported.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    report=commands.add_parser('report')
    report.add_argument('file')
    meter=commands.add_parser('meter')
    meter.add_argument('file',help='local statusline JSONL')
    meter.add_argument('--before',type=int,required=True,help='1-based line number')
    meter.add_argument('--after',type=int,required=True,help='1-based line number')
    meter.add_argument('--confirm-isolated',action='store_true',help='confirm same session and no other account usage')
    scope=commands.add_parser('fixtures')
    scope.add_argument('files',nargs='+')
    scope.add_argument('--confirm-synthetic',action='store_true',required=True)
    args=parser.parse_args()
    try:
        if args.command=='report':
            result=report_audit(json.loads(read_bounded(args.file)))
        elif args.command=='meter':
            lines=read_bounded(args.file).splitlines()
            if not 1<=args.before<args.after<=len(lines):
                raise ValueError('Choose increasing valid line numbers')
            result=meter_pair(json.loads(lines[args.before-1]),json.loads(lines[args.after-1]),
                              isolated=args.confirm_isolated)
        else:
            if not 1<=len(args.files)<=MAX_SOURCES:
                raise ValueError('Select 1 to 8 synthetic transcript fixtures')
            result=scope_audit([read_bounded(p) for p in args.files])
        print(json.dumps(result,indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,RecursionError):
        print('PW offline audit: invalid or unreadable diagnostic input.',file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':
    sys.exit(main())
