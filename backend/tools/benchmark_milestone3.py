"""Real HTTP latency measurement. Never saves analysis text or invents pilot decisions."""
import argparse
import asyncio
import json
import math
import os
import platform
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx


def percentile(values, q):
    ordered=sorted(values)
    if not ordered: return None
    position=(len(ordered)-1)*q
    low=int(math.floor(position)); high=int(math.ceil(position))
    return ordered[low]+(ordered[high]-ordered[low])*(position-low)


async def benchmark(args):
    token=os.getenv('MOODMENTOR_BENCH_TOKEN')
    if not token: raise SystemExit('Set MOODMENTOR_BENCH_TOKEN to your test-account JWT; do not put tokens in reports.')
    headers={'Authorization':'Bearer '+token}
    inputs=['I appreciate the progress our team made today.',
            'I feel worried about the deadline and frustrated by the delay.',
            'The meeting starts at ten in conference room three.']
    payload={'text':inputs[0],'mode':args.mode,'save':False,'notice_version':'wellness-v1'}
    if args.endpoint=='/recommend': payload={'text':inputs[0],'mode':args.mode}
    semaphore=asyncio.Semaphore(args.concurrency)
    samples=[]; statuses=Counter()
    async with httpx.AsyncClient(base_url=args.base_url.rstrip('/')+'/',headers=headers,timeout=90,trust_env=False) as client:
        async def request(i, measured=True):
            async with semaphore:
                body={**payload,'text':inputs[i%len(inputs)]}
                start=time.perf_counter()
                try:
                    if args.endpoint in ['/history','/recommendations/analytics']:
                        response=await client.get(args.endpoint.lstrip('/'))
                    else: response=await client.post(args.endpoint.lstrip('/'),json=body)
                    status=str(response.status_code)
                    # A 200 with unavailable mixed inference is not a successful mixed benchmark.
                    if args.mode=='mixed' and args.endpoint in ['/analyze','/recommend'] and response.is_success:
                        if response.json().get('model_error'): status='model_unavailable'
                except httpx.RequestError: status='transport_error'
                elapsed=(time.perf_counter()-start)*1000
                if measured: samples.append(elapsed); statuses[status]+=1
                return status
        warmup=await asyncio.gather(*(request(i,False) for i in range(args.warmup)))
        if any(status!='200' for status in warmup): raise SystemExit('Warm-up failed: '+str(Counter(warmup)))
        start=time.perf_counter()
        await asyncio.gather(*(request(i) for i in range(args.requests)))
        duration=time.perf_counter()-start
    failures=sum(n for status,n in statuses.items() if status!='200')
    report={'timestamp_utc':datetime.now(timezone.utc).isoformat(),'endpoint':args.endpoint,'mode':args.mode,
            'requests':args.requests,'concurrency':args.concurrency,'warmup_requests':args.warmup,
            'p50_ms':percentile(samples,.50),'p95_ms':percentile(samples,.95),'p99_ms':percentile(samples,.99),
            'statuses':dict(statuses),'errors':failures,'error_rate':failures/args.requests,
            'duration_seconds':duration,'requests_per_second':args.requests/duration,
            'target_p95_ms':500,'target_met':percentile(samples,.95)<500 and failures==0,
            'client_platform':platform.platform(),'python':platform.python_version(),
            'input_character_lengths':[len(text) for text in inputs],
            'history_fixture_rows':args.history_records,
            'measurement':'Client HTTP end-to-end; warmed model; no saved entries; no pilot feedback generated.',
            'server_hardware':args.server_hardware}
    Path(args.output).parent.mkdir(parents=True,exist_ok=True)
    Path(args.output).write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--base-url',default='http://127.0.0.1:8000/api/v1')
    p.add_argument('--endpoint',choices=['/analyze','/recommend','/history','/recommendations/analytics'],default='/analyze')
    p.add_argument('--mode',choices=['vader','mixed'],default='vader')
    p.add_argument('--requests',type=int,default=100)
    p.add_argument('--warmup',type=int,default=5)
    p.add_argument('--concurrency',type=int,default=1)
    p.add_argument('--server-hardware',required=True,help='Describe server CPU/GPU/RAM and model; never include secrets')
    p.add_argument('--history-records',type=int,help='Known populated history fixture size, if applicable')
    p.add_argument('--output',default='reports/milestone3/latency.json')
    args=p.parse_args()
    if min(args.requests,args.concurrency,args.warmup)<1: p.error('Requests, concurrency and warmup must be positive')
    asyncio.run(benchmark(args))
