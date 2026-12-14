import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probe'))
from offline_audit import report_audit, meter_pair, scope_audit


def snapshot(n):
    return {'event':'Stop','main_transcript_usable':True,'unique_messages':1,
            'counts':[{'model':'claude-opus','input':2,'output':3,'cache_read':n,'cache_write':5}]}


def test_report_latest_not_sum():
    r=report_audit({'events':[snapshot(10),snapshot(20),{'event':'SessionEnd'}]})
    assert r['raw_tokens']==30 and r['cache_share_percent']==83.3333
    assert r['usable_checkpoints']==2 and not r['accounting_complete']
    assert r['last_event']=='SessionEnd'
    with pytest.raises(ValueError):
        report_audit({'events':[snapshot(20),snapshot(10)]})
    assert report_audit({'events':[{'event':'SessionStart'}]})['counts'] is None


def reading(time,percent,reset=100,model='claude-opus'):
    return {'observed_at':time,'model':model,'rate_limits':{
        'five_hour':{'used_percentage':percent,'resets_at':reset}}}


def test_meter_no_calibration_or_false_delta():
    assert meter_pair(reading(1,10),reading(2,10),isolated=True)['windows']['five_hour']['status']=='meter_unchanged'
    r=meter_pair(reading(1,10),reading(2,10.5),isolated=True)
    assert r['windows']['five_hour']['delta_pp']==0.5 and not r['provider_quota_calibrated']
    assert r['windows']['seven_day']['status']=='reading_unavailable'
    assert meter_pair(reading(1,10),reading(2,11))['windows']['five_hour']['status']=='concurrent_usage_unexcluded'
    assert meter_pair(reading(1,10),reading(100,11),isolated=True)['windows']['five_hour']['status']=='reset_or_decrease'
    assert meter_pair(reading(1,10),reading(2,11,model='claude-sonnet'),isolated=True)['windows']['five_hour']['status']=='model_unknown_or_changed'


def message(mid,n=5):
    return json.dumps({'type':'assistant','message':{'id':mid,'model':'claude-opus-5-5',
        'content':'private fixture text','usage':{'input_tokens':n,'output_tokens':2,
        'cache_read_input_tokens':3,'cache_creation_input_tokens':4}}})


def test_cross_source_dedup_and_privacy():
    r=scope_audit([message('private-id')+'\n'+message('other-id'),message('private-id')])
    assert r['overlapping_message_ids']==1 and r['fixture_totals_usable']
    assert r['deduplicated_counts'][0]['input']==10
    assert r['subagent_coverage']=='unverified'
    assert 'private-id' not in json.dumps(r) and 'private fixture text' not in json.dumps(r)


def test_conflicting_or_incomplete_sources_are_not_settled():
    r=scope_audit([message('same',5),message('same',6)])
    assert r['conflicting_message_ids']==1 and r['deduplicated_counts'] is None
    assert not scope_audit([message('a'),'not-json'])['fixture_totals_usable']
    assert not scope_audit([message('a'),''])['fixture_totals_usable']
