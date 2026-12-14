#!/usr/bin/env python3
"""Read only the current synthetic probe session. Emit aggregates, never transcript text.
No HTTP requests, account scraping, provider credentials or recursive file searches.
Cloud behavior is intentionally unverified. A missing field is not zero usage.
"""
import json, sys
from pathlib import Path

FIELDS={'input':'input_tokens','output':'output_tokens','cache_read':'cache_read_input_tokens','cache_write':'cache_creation_input_tokens'}

def family(model):
    if not isinstance(model,str): return None
    for name in ('sonnet','haiku','opus'):
        if model.startswith('claude-') and name in model.split('-'): return 'claude-'+name
    return None

def extract(path):
    messages={}; missing=0; errors=0
    with Path(path).open(encoding='utf-8') as stream:
        for line in stream:
            if not line.strip(): continue
            try: row=json.loads(line)
            except json.JSONDecodeError: errors+=1; continue
            if not isinstance(row,dict) or row.get('type')!='assistant': continue
            msg=row.get('message')
            if not isinstance(msg,dict): missing+=1; continue
            model=family(msg.get('model')); mid=msg.get('id'); usage=msg.get('usage')
            if not model or not mid or not isinstance(usage,dict): missing+=1; continue
            if any(type(usage.get(field)) is not int or usage[field]<0 for field in ('input_tokens','output_tokens')): missing+=1; continue
            # Missing cache counts may be legitimate on some records, but flag uncertainty.
            if any(type(usage.get(field)) is not int or usage[field]<0 for field in FIELDS.values()): missing+=1; continue
            values={k:usage[field] for k,field in FIELDS.items()}
            prior=messages.get(mid)
            if prior and prior['model']!=model: errors+=1; continue
            messages[mid]={'model':model,**{k:max(v,prior[k] if prior else 0) for k,v in values.items()}}
    totals={}
    for row in messages.values():
        model=row['model']; bucket=totals.setdefault(model,{'model':model,**dict.fromkeys(FIELDS,0)})
        for k in FIELDS: bucket[k]+=row[k]
    return {'counts':list(totals.values()),'unique_messages':len(messages),'missing_records':missing,'parse_errors':errors,
            'main_transcript_usable':bool(messages) and not(missing or errors),'subagent_coverage':'unverified'}

def write_event(event):
    # Fixed path under probe repo; ignored by git. Only synthetic task aggregates are retained.
    root=Path(__file__).resolve().parents[1]; target=root/'.pw-probe';target.mkdir(exist_ok=True)
    with (target/'events.jsonl').open('a',encoding='utf-8') as f: f.write(json.dumps(event)+'\n')

def main():
    mode=sys.argv[1] if len(sys.argv)>1 else 'hook'
    try: payload=json.load(sys.stdin)
    except (ValueError,OSError): payload={}
    if not isinstance(payload,dict): payload={}
    if mode=='statusline':
        from status_meter import observation, append_local, display
        import os
        model = payload.get('model')
        record = observation(payload, family(model.get('id')) if isinstance(model,dict) else None)
        if os.getenv('PW_PROBE_MODE') == 'local-meter':
            try:
                append_local(Path(__file__).resolve().parents[1], record)
            except (OSError, ValueError):
                print('PW local meter: recording unavailable');return
            print(display(record));return
        if os.getenv('PW_PROBE_MODE') == 'scheduled-synthetic' and os.getenv('PW_PROBE_CLOUD_STATUSLINE') == '1':
            from cloud_status import record_callback
            record_callback(Path(__file__).resolve().parents[1], payload)
        if os.getenv('PW_PROBE_MODE') != 'scheduled-synthetic':
            # Preserve the existing manual diagnostic, with validated aggregate fields.
            write_event(record)
        print('PW synthetic telemetry probe');return
    result={'event':payload.get('hook_event_name','unknown'),'transcript_accessible':False}
    path=payload.get('transcript_path')
    if isinstance(path,str):
        try: result.update(extract(path));result['transcript_accessible']=True
        except (OSError,UnicodeError): pass
    write_event(result)
    # No stdout for hooks: avoid injecting data or interfering with normal execution.

if __name__=='__main__': main()
