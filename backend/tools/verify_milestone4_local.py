"""Isolated PostgreSQL tests and demo API. No production accounts or data are used."""
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import time
import uuid

import httpx
import psycopg2
from psycopg2 import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.core.config import settings


def main():
    os.chdir(ROOT)
    folder = ROOT/'reports/milestone4'; folder.mkdir(parents=True,exist_ok=True)
    evidence = ROOT.parent/'output/milestone4/evidence'; evidence.mkdir(parents=True,exist_ok=True)
    stop = folder/'stop.signal'; stop.unlink(missing_ok=True)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',8014))
    name = 'moodmentor_m4_test_'+uuid.uuid4().hex[:12]
    assert re.fullmatch(r'moodmentor_m4_test_[0-9a-f]{12}',name)
    url = make_url(settings.DATABASE_URL)
    conn = psycopg2.connect(host=url.host,port=url.port or 5432,user=url.username,password=url.password,dbname=url.database,connect_timeout=5)
    conn.autocommit=True
    created=False; server=None; log=None
    try:
        with conn.cursor() as cursor: cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        created=True
        test_url=url.set(database=name).render_as_string(hide_password=False)
        model_path=Path(settings.EMOTION_MODEL_PATH).resolve()
        env={**os.environ,'DATABASE_URL':test_url,'M4_TEST_DATABASE_URL':test_url,'DB_NAME':name,
             'SECRET_KEY':secrets.token_urlsafe(48),'INSTANCE_ID':name,'EMOTION_MODEL_PATH':str(model_path),
             'CORS_ORIGINS':'http://localhost:3004,http://127.0.0.1:3004','EMOTION_CPU_THREADS':'2'}
        result=subprocess.run([sys.executable,'-m','unittest','tests.test_milestone4','-v'],env=env,cwd=ROOT,capture_output=True,text=True)
        (evidence/'postgres-m4-tests.log').write_text(result.stdout+result.stderr,encoding='utf-8')
        if result.returncode: raise RuntimeError('PostgreSQL tests failed; inspect postgres-m4-tests.log')
        log=(folder/'api.log').open('w',encoding='utf-8')
        server=subprocess.Popen([sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8014'],
                                env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        base='http://127.0.0.1:8014/api/v1'
        with httpx.Client(timeout=90,trust_env=False) as client:
            for _ in range(90):
                if server.poll() is not None: raise RuntimeError('Demo API exited; inspect reports/milestone4/api.log')
                try:
                    health=client.get('http://127.0.0.1:8014/health',timeout=2)
                    if health.is_success and health.json().get('instance')==name: break
                except httpx.RequestError: pass
                time.sleep(1)
            else: raise RuntimeError('Demo API did not start')
            email='m4-demo-'+uuid.uuid4().hex[:8]+'@example.org'
            registered=client.post(base+'/auth/register',json={'email':email,'password':'demo-password','role':'employee'})
            registered.raise_for_status(); account=registered.json()
            # Warm model availability for the UI; cold CLI benchmark is measured separately.
            status=client.get(base+'/emotions/status',headers={'Authorization':'Bearer '+account['access_token']})
            status.raise_for_status()
        (folder/'browser-session.json').write_text(json.dumps({'api_url':base,'email':email,'password':'demo-password','account':account,'model_available':status.json().get('available')}),encoding='utf-8')
        # Capture API contracts without credentials/private records.
        with httpx.Client(timeout=30,trust_env=False) as client:
            spec=client.get('http://127.0.0.1:8014/openapi.json');spec.raise_for_status()
        (evidence/'openapi.json').write_text(json.dumps(spec.json(),indent=2),encoding='utf-8')
        print('READY: isolated demo API on 8014. Stop via backend/reports/milestone4/stop.signal.',flush=True)
        deadline=time.monotonic()+3600
        while not stop.exists() and time.monotonic()<deadline: time.sleep(1)
    finally:
        if server:
            server.terminate()
            try: server.wait(timeout=15)
            except subprocess.TimeoutExpired: server.kill();server.wait(timeout=5)
        if log:log.close()
        if created:
            with conn.cursor() as cursor:
                cursor.execute('SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()',(name,))
                cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))
            print('Removed isolated database: '+name,flush=True)
        conn.close()


if __name__=='__main__':main()
