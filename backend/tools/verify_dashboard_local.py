"""Disposable PostgreSQL/API fixture for dashboard browser checks. No pilot data."""
import asyncio
from datetime import datetime, timedelta, timezone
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
sys.path.insert(0, str(ROOT))
from app.core.config import settings


async def seed(url, admin_id, employee_id):
    from sqlalchemy import update
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.models.user import User
    from app.models.checkin import CheckInLog
    from app.models.emotion import EmotionLog
    from app.models.recommendation import Recommendation
    engine = create_async_engine(url)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            await db.execute(update(User).where(User.id == admin_id).values(role='admin'))
            now = datetime.now(timezone.utc)
            for i in range(25):
                created = now - timedelta(days=i * 4)
                journal = CheckInLog(user_id=employee_id, raw_text=f'Synthetic dashboard fixture {i + 1}.', preprocessed_text='synthetic fixture', vader_scores={'pos': .2, 'neu': .6, 'neg': .2, 'compound': 0}, sentiment_tag='Neutral', created_at=created)
                db.add(journal)
                await db.flush()
                labels = ['joy', 'optimism'] if i % 3 == 0 else ['fear', 'anger'] if i % 3 == 1 else ['sadness']
                db.add(EmotionLog(user_id=employee_id, text=journal.raw_text, created_at=created, prediction={'journal_id': journal.id, 'transformer': {'emotions': [{'label': label, 'confidence': .8} for label in labels]}}))
                for label in labels:
                    db.add(Recommendation(user_id=employee_id, analysis_id=journal.id, catalog_key=label, title=f'Synthetic {label} suggestion', body='Synthetic browser fixture, not a pilot response.', reason='Dashboard verification only.', emotion_tags=[label], created_at=created, decision=['accepted', 'rejected', 'pending'][i % 3], decision_at=created if i % 3 != 2 else None))
            await db.commit()
    finally:
        await engine.dispose()


def main():
    os.chdir(ROOT)
    output = ROOT / 'reports/dashboard'
    output.mkdir(parents=True, exist_ok=True)
    stop = output / 'stop.signal'
    stop.unlink(missing_ok=True)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 8012))
    name = 'moodmentor_dashboard_test_' + uuid.uuid4().hex[:12]
    assert re.fullmatch(r'moodmentor_dashboard_test_[0-9a-f]{12}', name)
    url = make_url(settings.DATABASE_URL)
    admin = psycopg2.connect(host=url.host, port=url.port or 5432, user=url.username, password=url.password, dbname=url.database, connect_timeout=5)
    admin.autocommit = True
    created = False
    server = None
    log = None
    try:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(name)))
        created = True
        test_url = url.set(database=name).render_as_string(hide_password=False)
        env = {**os.environ, 'DATABASE_URL': test_url, 'DASHBOARD_TEST_DATABASE_URL': test_url, 'DB_NAME': name, 'SECRET_KEY': secrets.token_urlsafe(48), 'INSTANCE_ID': name, 'CORS_ORIGINS': 'http://localhost:3003,http://127.0.0.1:3003'}
        result = subprocess.run([sys.executable, '-m', 'unittest', 'tests.test_dashboard', '-q'], cwd=ROOT, env=env, capture_output=True, text=True)
        (output / 'postgres-tests.log').write_text(result.stdout + result.stderr, encoding='utf-8')
        if result.returncode:
            raise RuntimeError('PostgreSQL tests failed; inspect reports/dashboard/postgres-tests.log')
        # Tests leave synthetic accounts; the disposable API accounts below are distinct.
        log = (output / 'server.log').open('w', encoding='utf-8')
        server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8012'], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        base = 'http://127.0.0.1:8012/api/v1'
        with httpx.Client(timeout=30, trust_env=False) as client:
            for _ in range(60):
                if server.poll() is not None:
                    raise RuntimeError('Disposable API exited; inspect server.log')
                try:
                    response = client.get('http://127.0.0.1:8012/health')
                    if response.is_success and response.json().get('instance') == name:
                        break
                except httpx.RequestError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError('API did not start')
            accounts = {}
            for role in ['admin', 'employee']:
                email = f'dashboard-{role}-{uuid.uuid4().hex[:8]}@example.org'
                result = client.post(base + '/auth/register', json={'email': email, 'password': 'test-password'})
                result.raise_for_status()
                accounts[role] = {**result.json(), 'email': email, 'password': 'test-password'}
            asyncio.run(seed(test_url, accounts['admin']['user']['id'], accounts['employee']['user']['id']))
            for role in accounts:
                result = client.post(base + '/auth/login', json={'email': accounts[role]['email'], 'password': accounts[role]['password']})
                result.raise_for_status()
                accounts[role].update(result.json())
            for role, status in [('admin', 200), ('employee', 403)]:
                result = client.get(base + '/admin/analytics', headers={'Authorization': 'Bearer ' + accounts[role]['access_token']})
                assert result.status_code == status
            result = client.get(base + '/analytics/dashboard', headers={'Authorization': 'Bearer ' + accounts['employee']['access_token']})
            result.raise_for_status()
            assert result.json()['total_analyses'] == 25
        (output / 'browser-session.json').write_text(json.dumps({'api_url': base, 'accounts': accounts}), encoding='utf-8')
        print('READY: PostgreSQL dashboard tests passed; synthetic fixture API on 8012. Stop via reports/dashboard/stop.signal.', flush=True)
        deadline = time.monotonic() + 1200
        while not stop.exists() and time.monotonic() < deadline:
            time.sleep(1)
    finally:
        if server:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill(); server.wait(timeout=5)
        if log:
            log.close()
        if created:
            with admin.cursor() as cursor:
                cursor.execute('SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname=%s AND pid<>pg_backend_pid()', (name,))
                cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(name)))
            print('Removed isolated test database: ' + name, flush=True)
        admin.close()


if __name__ == '__main__':
    main()
