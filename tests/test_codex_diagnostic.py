import asyncio
import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'probe'))
from codex_diagnostic import summarize_limits, inspect, audit_exec, ProbeError


def window(minutes,percent=10,reset=1000):
    return {'windowDurationMins':minutes,'usedPercent':percent,'resetsAt':reset}


def test_duration_mapping_and_no_sensitive_values():
    result={'accountId':'private','rateLimitsByLimitId':{'codex':{
        'primary':window(10080),'secondary':window(300),'credits':{'balance':'private'}}},
        'ordinaryUsageAllowed':True}
    output=summarize_limits(result,now=10)
    assert output['five_hour']['percentage_available'] and output['seven_day']['reset_future']
    assert output['ordinary_usage_permission']=='allowed'
    assert 'private' not in json.dumps(output)
    assert not output['provider_quota_calibrated']


def test_missing_and_ambiguous_windows():
    r=summarize_limits({'rateLimits':{'primary':window(10080,True,None)}},now=10)
    assert not r['five_hour']['percentage_available']
    assert not r['seven_day']['percentage_available'] and not r['seven_day']['reset_available']
    with pytest.raises(ProbeError):
        summarize_limits({'rateLimitsByLimitId':{'other':{}}})
    with pytest.raises(ProbeError):
        summarize_limits({'rateLimits':{'primary':window(300),'secondary':window(300)}})


class FakeRpc:
    def __init__(self,kind):
        self.kind=kind
        self.calls=[]
    async def send(self,method,params):
        self.calls.append(method)
    async def call(self,method,params,request_id):
        self.calls.append(method)
        if method=='account/read':
            assert params=={'refreshToken':False}
            return {'account':{'type':self.kind,'email':'private'}}
        if method=='account/rateLimits/read':
            return {'rateLimits':{'primary':window(300)}}
        return {}


def test_only_read_only_methods():
    rpc=FakeRpc('chatgpt')
    result=asyncio.run(inspect(rpc))
    assert rpc.calls==['initialize','initialized','account/read','account/rateLimits/read']
    assert not result['inference_started']
    rpc=FakeRpc('apiKey')
    with pytest.raises(ProbeError):
        asyncio.run(inspect(rpc))
    assert 'account/rateLimits/read' not in rpc.calls


def test_single_turn_report_no_double_count():
    line=json.dumps({'type':'turn.completed','usage':{
        'input_tokens':100,'cached_input_tokens':20,'output_tokens':10},
        'secret':'private'})
    result=audit_exec(line)
    assert result['single_turn_usage_usable'] and result['usage']['input_tokens']==100
    assert 'private' not in json.dumps(result)
    assert not audit_exec(line+'\n'+line)['single_turn_usage_usable']
    assert not audit_exec(line+'\n{"type":"turn.failed"}')['single_turn_usage_usable']
    assert not audit_exec('{"type":"turn.completed","usage":{}}')['single_turn_usage_usable']
