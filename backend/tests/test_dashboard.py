"""Dashboard aggregation, access control, multi-label denominators and live telemetry."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, update, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.api.routes_auth import router as auth_router
from app.api.routes_dashboard import router, emotion_dashboard
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.base import Base
from app.models.user import User
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation, RecommendationComment, RecommendationFeedback, ProcessingReceipt
from app.services.api_metrics import ApiMetrics, ApiMetricsMiddleware


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = os.getenv('DASHBOARD_TEST_DATABASE_URL', 'sqlite+aiosqlite:///:memory:')
        if not url.startswith('sqlite') and not (make_url(url).database or '').startswith('moodmentor_dashboard_test_'):
            raise ValueError('Use a dedicated moodmentor_dashboard_test_* PostgreSQL database')
        cls.engine = create_async_engine(url, **({'poolclass': NullPool} if not url.startswith('sqlite') else {}))
        cls.sessions = async_sessionmaker(cls.engine, expire_on_commit=False)
        async def setup():
            async with cls.engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        asyncio.run(setup())
        cls.app = FastAPI()
        cls.app.include_router(router, prefix='/api/v1')
        cls.app.include_router(auth_router, prefix='/api/v1')
        async def database():
            async with cls.sessions() as db:
                if db.get_bind().dialect.name == 'postgresql':
                    # UTC reporting must not depend on the server/session timezone.
                    await db.execute(text("SET TIME ZONE 'Pacific/Auckland'"))
                yield db
        cls.app.dependency_overrides[get_db] = database
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        asyncio.run(cls.engine.dispose())

    def setUp(self):
        async def seed():
            async with self.sessions() as db:
                for model in [RecommendationComment, RecommendationFeedback, ProcessingReceipt, Recommendation, EmotionLog, CheckInLog, User]:
                    await db.execute(delete(model))
                for name, role in [('alice', 'employee'), ('bob', 'hr_officer'), ('admin', 'admin')]:
                    db.add(User(id=name, email=name + '@example.org', hashed_password='unused', role=role))
                await db.commit()
        asyncio.run(seed())

    def headers(self, name):
        # Token role cannot grant admin; the database role is authoritative.
        return {'Authorization': 'Bearer ' + create_access_token(name, role='admin')}

    def test_dashboard_includes_all_rows_and_excludes_other_accounts(self):
        now = datetime.now(timezone.utc)
        async def seed():
            async with self.sessions() as db:
                for i in range(25):
                    labels = ['joy', 'fear'] if i < 24 else []
                    db.add(EmotionLog(user_id='alice', text='PRIVATE JOURNAL', prediction={'transformer': {'emotions': [{'label': label} for label in labels]}}, created_at=now))
                db.add(EmotionLog(user_id='bob', text='BOB PRIVATE', prediction={'transformer': {'emotions': [{'label': 'anger'}]}}, created_at=now))
                await db.commit()
        asyncio.run(seed())
        response = self.client.get('/api/v1/analytics/dashboard', headers=self.headers('alice'))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['total_analyses'], 25)
        self.assertEqual(data['label_selections'], 48)
        self.assertEqual(data['without_selected_emotions'], 1)
        self.assertEqual({item['label'] for item in data['distribution']}, {'joy', 'fear'})
        self.assertEqual(data['distribution'][0]['selection_percent'], 50)
        self.assertEqual(data['distribution'][0]['entry_percent'], 96)
        self.assertEqual(data['trends']['weekly'][-1]['entries'], 25)
        self.assertNotIn('PRIVATE', response.text)
        self.assertEqual(self.client.get('/api/v1/analytics/dashboard').status_code, 401)

    def test_period_boundaries_zero_filling_and_empty_state(self):
        now = datetime(2026, 1, 5, tzinfo=timezone.utc)  # Monday
        rows = [({'transformer': {'emotions': [{'label': 'sadness'}, {'label': 'sadness'}]}}, now - timedelta(seconds=1)),
                ({'transformer': {'emotions': [{'label': 'fear'}]}}, now),
                ({'transformer': {'emotions': []}}, datetime(2025, 12, 31, 23, 59))]
        data = emotion_dashboard(rows, now)
        self.assertEqual(data['label_selections'], 2)  # Duplicate labels do not inflate counts.
        self.assertEqual(len(data['trends']['weekly']), 12)
        self.assertEqual(len(data['trends']['monthly']), 12)
        self.assertEqual(data['trends']['weekly'][-2]['entries'], 2)
        self.assertEqual(data['trends']['weekly'][-1]['counts']['fear'], 1)
        self.assertEqual(data['trends']['monthly'][-2]['entries'], 1)
        self.assertEqual(data['trends']['monthly'][-1]['entries'], 2)
        self.assertEqual(data['trends']['weekly'][0]['entries'], 0)
        empty = emotion_dashboard([], now)
        self.assertEqual(empty['distribution'], [])
        self.assertEqual(empty['total_analyses'], 0)

    def test_admin_totals_denominators_and_private_data(self):
        async def seed():
            async with self.sessions() as db:
                db.add(CheckInLog(id='entry', user_id='alice', raw_text='SECRET TEXT', preprocessed_text='SECRET TEXT', vader_scores={}, sentiment_tag='Neutral'))
                await db.flush()
                for i, decision in enumerate(['accepted', 'rejected', 'pending', 'pending']):
                    db.add(Recommendation(id=str(i), user_id='alice', analysis_id='entry', catalog_key=str(i), title='SECRET TITLE', body='SECRET BODY', reason='SECRET REASON', emotion_tags=['fear'], decision=decision))
                # Linked emotion storage must not double-count saved analyses.
                db.add(EmotionLog(user_id='alice', text='SECRET EMOTION', prediction={'journal_id': 'entry'}))
                await db.commit()
        asyncio.run(seed())
        response = self.client.get('/api/v1/admin/analytics', headers=self.headers('admin'))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['registered_users'], 3)
        self.assertEqual(data['saved_analyses'], 1)
        self.assertEqual(data['recommendations_generated'], 4)
        self.assertEqual(data['acceptance_rate_percent'], 25)
        self.assertEqual(data['answered_acceptance_rate_percent'], 50)
        self.assertEqual(len(data['usage']), 30)
        self.assertEqual(sum(row['count'] for row in data['usage']), 4)
        self.assertNotIn('SECRET', response.text)
        self.assertNotIn('example.org', response.text)

    def test_admin_access_is_server_enforced_and_cannot_be_self_registered(self):
        path = '/api/v1/admin/analytics'
        self.assertEqual(self.client.get(path).status_code, 401)
        for name in ['alice', 'bob']:
            self.assertEqual(self.client.get(path, headers=self.headers(name)).status_code, 403)
        self.assertEqual(self.client.post('/api/v1/auth/register', json={'email': 'bad@example.org', 'password': 'test-password', 'role': 'admin'}).status_code, 422)
        self.assertEqual(self.client.get(path, headers=self.headers('admin')).status_code, 200)
        async def revoke():
            async with self.sessions() as db:
                await db.execute(update(User).where(User.id == 'admin').values(role='employee'))
                await db.commit()
        asyncio.run(revoke())
        self.assertEqual(self.client.get(path, headers=self.headers('admin')).status_code, 403)

    def test_empty_admin_rates_are_unknown_not_fabricated_zero(self):
        data = self.client.get('/api/v1/admin/analytics', headers=self.headers('admin')).json()
        self.assertIsNone(data['acceptance_rate_percent'])
        self.assertIsNone(data['answered_acceptance_rate_percent'])
        self.assertEqual(data['saved_analyses'], 0)


class ApiMetricsTests(unittest.TestCase):
    def test_capacity_window_percentiles_and_unique_activity(self):
        metrics = ApiMetrics(capacity=3)
        with patch('app.services.api_metrics.time', return_value=100000):
            metrics.touch('alice'); metrics.touch('alice'); metrics.touch('bob')
            for status, duration in [(200, 1), (200, 2), (422, 3), (503, 10)]:
                metrics.record('POST /api/v1/analyze', status, duration)
            data = metrics.snapshot()
            self.assertEqual(data['requests'], 3)
            self.assertEqual(data['active_users'], 2)
            self.assertEqual(data['p95_ms'], 10)
            self.assertEqual(data['errors'], 2)
            self.assertEqual(data['server_errors'], 1)
            self.assertEqual(data['error_rate_percent'], 66.67)
        with patch('app.services.api_metrics.time', return_value=200000):
            data = metrics.snapshot()
            self.assertEqual(data['requests'], 0)
            self.assertEqual(data['active_users'], 0)
            self.assertIsNone(data['mean_ms'])

    def test_middleware_normalizes_routes_and_records_errors_without_request_data(self):
        app = FastAPI()
        app.add_middleware(ApiMetricsMiddleware)
        @app.get('/api/v1/cards/{card_id}')
        def card(card_id: str):
            raise HTTPException(404, 'Not found')
        @app.get('/api/v1/crash')
        def crash():
            raise RuntimeError('test exception')
        metrics = ApiMetrics()
        with patch('app.services.api_metrics.api_metrics', metrics), TestClient(app, raise_server_exceptions=False) as client:
            self.assertEqual(client.get('/api/v1/cards/private-id?secret=hidden').status_code, 404)
            self.assertEqual(client.get('/api/v1/crash').status_code, 500)
            client.get('/health')
            data = metrics.snapshot()
        self.assertEqual(data['requests'], 2)
        self.assertEqual(data['server_errors'], 1)
        self.assertNotIn('private-id', str(data))
        self.assertNotIn('hidden', str(data))


if __name__ == '__main__':
    unittest.main()
