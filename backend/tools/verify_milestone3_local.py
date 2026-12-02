"""Temporary PostgreSQL integration/latency environment; no production data changes.

Creates a fresh uniquely named database, keeps the real API running for browser checks,
then removes only that database. Write reports/milestone3/stop.signal to finish early.
"""
import json
import os
import platform
import re
import secrets
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
import psycopg2
from psycopg2 import sql
from sqlalchemy.engine import make_url

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.core.config import settings


def main():
    os.chdir(ROOT)
    output=ROOT/'reports/milestone3'
    output.mkdir(parents=True,exist_ok=True)
    signal=output/'stop.signal'
    if signal.exists(): signal.unlink()
    port=8011
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',port))  # Refuse to replace an existing service.
    db_name='moodmentor_m3_test_'+uuid.uuid4().hex[:12]
    assert re.fullmatch(r'moodmentor_m3_test_[0-9a-f]{12}',db_name)
    url=make_url(settings.DATABASE_URL)
    admin=psycopg2.connect(host=url.host or '127.0.0.1',port=url.port or 5432,
                          user=url.username,password=url.password,dbname=url.database,connect_timeout=5)
    admin.autocommit=True
    created=False; server=None; log=None
    try:
        with admin.cursor() as cursor: cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(db_name)))
        created=True
        test_url=url.set(database=db_name).render_as_string(hide_password=False)
        env={**os.environ,'DATABASE_URL':test_url,'M3_TEST_DATABASE_URL':test_url,'DB_NAME':db_name,
             'SECRET_KEY':secrets.token_urlsafe(48),'INSTANCE_ID':db_name,
             'CORS_ORIGINS':'http://localhost:3002,http://127.0.0.1:3002','OMP_NUM_THREADS':'2','MKL_NUM_THREADS':'2',
             'EMOTION_CPU_THREADS':os.getenv('EMOTION_CPU_THREADS','2')}
        print('Created isolated PostgreSQL test database:',db_name,flush=True)
        checked=subprocess.run([sys.executable,'-m','unittest','tests.test_milestone3','-v'],env=env,cwd=ROOT,
                                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (output/'postgres-integration.txt').write_text(checked.stdout,encoding='utf-8')
        print(checked.stdout,flush=True)
        if checked.returncode: raise RuntimeError('PostgreSQL integration tests failed')
        log=(output/'test-server.log').open('w',encoding='utf-8')
        server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(port)],
              env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        base=f'http://127.0.0.1:{port}'
        with httpx.Client(timeout=90,trust_env=False) as client:
            for _ in range(90):
                if server.poll() is not None: raise RuntimeError('Test API exited; inspect test-server.log')
                try:
                    health=client.get(base+'/health',timeout=2)
                    if health.is_success and health.json().get('instance')==db_name: break
                except httpx.RequestError: pass
                time.sleep(1)
            else: raise RuntimeError('Isolated API failed to start')
            email='m3-'+uuid.uuid4().hex[:8]+'@example.org'
            registered=client.post(base+'/api/v1/auth/register',json={'email':email,'password':'test-password','role':'employee'})
            registered.raise_for_status()
            auth=registered.json()
            # A realistic bounded history fixture, not real participant/pilot data.
            for i in range(20):
                seeded=client.post(base+'/api/v1/analyze',headers={'Authorization':'Bearer '+auth['access_token']},
                    json={'text':f'Synthetic test history entry {i+1}: The team meeting starts at ten.',
                          'mode':'vader','save':True,'notice_version':'wellness-v1'})
                seeded.raise_for_status()
        env['MOODMENTOR_BENCH_TOKEN']=auth['access_token']
        # Ephemeral credentials for this disposable test instance only; ignored by Git.
        (output/'browser-session.json').write_text(json.dumps({'api_url':base+'/api/v1',
              'token':auth['access_token'],'user':auth['user'],'email':email,'password':'test-password','instance':db_name}))
        model_metadata=json.loads((Path(settings.EMOTION_MODEL_PATH)/'milestone2.json').read_text(encoding='utf-8'))
        strategy='full text with clause evidence' if model_metadata.get('clause_evidence') else 'full text'
        hardware=f'{platform.processor()}; {os.cpu_count()} logical CPUs; CPU inference {env["EMOTION_CPU_THREADS"]} threads; FIFO micro-batches up to 8, 4 ms collection; local PostgreSQL; {model_metadata["base_model"]}; taxonomy {model_metadata.get("taxonomy")}; {strategy}'
        benchmarks=[]
        for endpoint,mode in [('/analyze','vader'),('/analyze','mixed'),('/recommend','vader'),('/history','vader')]:
            for concurrency in [1,5]:
                name=endpoint.strip('/').replace('/','-')+'-'+mode+'-c'+str(concurrency)
                target=output/(name+'.json')
                print('Measuring',name,flush=True)
                result=subprocess.run([sys.executable,'tools/benchmark_milestone3.py','--base-url',base+'/api/v1',
                    '--endpoint',endpoint,'--mode',mode,'--requests','100','--warmup','5','--concurrency',str(concurrency),
                    '--server-hardware',hardware,'--history-records','20','--output',str(target)],env=env,cwd=ROOT,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
                if result.returncode:
                    print('Benchmark unavailable:',name,result.stdout,flush=True)
                    benchmarks.append({'name':name,'error':'See benchmark execution output'})
                else:
                    report=json.loads(target.read_text())
                    print(name,'p95',round(report['p95_ms'],2),'ms; target met:',report['target_met'],flush=True)
                    benchmarks.append({'name':name,**report})
        (output/'latency-summary.json').write_text(json.dumps(benchmarks,indent=2))
        print('READY_FOR_BROWSER; disposable API:',base,'; stop via reports/milestone3/stop.signal',flush=True)
        deadline=time.monotonic()+1800
        while not signal.exists() and time.monotonic()<deadline:
            time.sleep(1)
    finally:
        if server:
            server.terminate()
            try: server.wait(timeout=15)
            except subprocess.TimeoutExpired: server.kill(); server.wait(timeout=15)
        if log: log.close()
        if created:
            assert re.fullmatch(r'moodmentor_m3_test_[0-9a-f]{12}',db_name)
            with admin.cursor() as cursor:
                cursor.execute('SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()',(db_name,))
                cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(db_name)))
            print('Removed isolated test database:',db_name,flush=True)
        admin.close()


if __name__=='__main__': main()
