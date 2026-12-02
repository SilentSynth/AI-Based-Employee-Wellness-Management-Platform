import asyncio
import csv
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader
from sqlalchemy import delete
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.api.routes_journal import router
from app.core.database import get_db
from app.core.security import create_access_token
from app.models.base import Base
from app.models.user import User
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation, RecommendationComment, RecommendationFeedback, ProcessingReceipt
from moodmentor import MoodMentor
from moodmentor.cli import main, read_texts
from moodmentor.exports import export_csv, export_pdf


class JournalSearchExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = os.getenv('M4_TEST_DATABASE_URL', 'sqlite+aiosqlite:///:memory:')
        if not url.startswith('sqlite') and not (make_url(url).database or '').startswith('moodmentor_m4_test_'):
            raise ValueError('Use an isolated moodmentor_m4_test_* database')
        cls.engine = create_async_engine(url, **({'poolclass':NullPool} if not url.startswith('sqlite') else {}))
        cls.sessions = async_sessionmaker(cls.engine, expire_on_commit=False)
        async def initialize():
            async with cls.engine.begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
        asyncio.run(initialize())
        cls.app = FastAPI(); cls.app.include_router(router, prefix='/api/v1')
        async def database():
            async with cls.sessions() as db:
                yield db
        cls.app.dependency_overrides[get_db] = database
        cls.client = TestClient(cls.app)

    @classmethod
    def tearDownClass(cls):
        cls.client.close(); asyncio.run(cls.engine.dispose())

    def setUp(self):
        async def seed():
            async with self.sessions() as db:
                for model in [RecommendationComment, RecommendationFeedback, ProcessingReceipt, Recommendation, EmotionLog, CheckInLog, User]:
                    await db.execute(delete(model))
                for name in ['alice','bob']:
                    db.add(User(id=name,email=name+'@example.org',hashed_password='unused',role='employee'))
                await db.flush()
                values = [('one','alice','A 100% deadline concern','Negative',1),('two','alice','I appreciate my team','Positive',2),
                          ('three','alice','=SUM(1,1) <script> Café','Neutral',3),('secret','bob','BOB PRIVATE deadline','Negative',1)]
                for id,owner,text,sentiment,day in values:
                    db.add(CheckInLog(id=id,user_id=owner,raw_text=text,preprocessed_text=text,sentiment_tag=sentiment,
                                     vader_scores={'compound':-.2,'pos':.1,'neu':.7,'neg':.2},created_at=datetime(2026,11,day,tzinfo=timezone.utc)))
                await db.flush()
                for id,labels in [('one',['fear','anger']),('two',['joy'])]:
                    db.add(EmotionLog(user_id='alice',text='Not used for matching',prediction={'journal_id':id,'transformer':{'emotions':[{'label':label,'confidence':.8} for label in labels]}}))
                db.add(Recommendation(id='card',user_id='alice',analysis_id='one',catalog_key='pause',title='Pause before responding',body='Choose a manageable step.',reason='Test fixture',emotion_tags=['fear'],decision='accepted'))
                await db.flush()
                db.add(RecommendationComment(user_id='alice',recommendation_id='card',comment='Private review comment'))
                await db.commit()
        asyncio.run(seed())
        self.auth = {'Authorization':'Bearer '+create_access_token('alice')}

    def search(self, **changes):
        return self.client.post('/api/v1/journal/search',json=changes,headers=self.auth)

    def test_combined_filters_literal_search_and_utc_dates(self):
        result = self.search(search='DEADLINE',sentiment='Negative',emotion='fear',date_from='2026-11-01',date_to='2026-11-01')
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual([row['id'] for row in result.json()['entries']],['one'])
        self.assertEqual(self.search(search='%').json()['total'],1)
        self.assertEqual(self.search(search='_').json()['total'],0)
        self.assertEqual(self.search(date_from='2026-11-02',date_to='2026-11-03').json()['total'],2)
        self.assertEqual(self.search(emotion='anger').json()['total'],1)
        self.assertEqual(self.search(emotion='disgust').json()['total'],0)

    def test_pagination_validation_and_isolation(self):
        first = self.search(limit=1).json(); second = self.search(limit=1,offset=1).json()
        self.assertEqual(first['total'],3); self.assertTrue(first['has_more'])
        self.assertNotEqual(first['entries'][0]['id'],second['entries'][0]['id'])
        self.assertNotIn('BOB PRIVATE',self.search().text)
        self.assertEqual(self.client.post('/api/v1/journal/search',json={}).status_code,401)
        for values in [{'date_from':'2026-11-03','date_to':'2026-11-01'},{'emotion':'madeup'},{'limit':101},{'offset':-1}]:
            self.assertEqual(self.search(**values).status_code,422)

    def test_csv_export_matches_filters_preserves_feedback_and_blocks_formulas(self):
        result = self.client.post('/api/v1/journal/export',json={'format':'csv','emotion':'fear'},headers=self.auth)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.headers['cache-control'],'no-store')
        records = list(csv.DictReader(io.StringIO(result.content.decode('utf-8-sig'))))
        self.assertEqual(len(records),1); self.assertEqual(records[0]['entry_id'],'one')
        self.assertIn('Private review comment',records[0]['suggestions_and_feedback'])
        self.assertNotIn('BOB PRIVATE',result.text)
        all_rows = self.client.post('/api/v1/journal/export',json={'format':'csv'},headers=self.auth)
        rows = list(csv.DictReader(io.StringIO(all_rows.content.decode('utf-8-sig'))))
        self.assertTrue(next(row['text'] for row in rows if row['entry_id']=='three').startswith("'=SUM"))
        self.assertEqual(self.client.post('/api/v1/journal/export',json={'format':'csv'}).status_code,401)

    def test_pdf_export_contains_original_saved_results_and_empty_export(self):
        result = self.client.post('/api/v1/journal/export',json={'format':'pdf','emotion':'fear'},headers=self.auth)
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.content.startswith(b'%PDF'))
        text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(result.content)).pages)
        for expected in ['A 100% deadline concern','fear','anger','Private review comment']:
            self.assertIn(expected,text)
        self.assertNotIn('BOB PRIVATE',text)
        empty = self.client.post('/api/v1/journal/export',json={'format':'pdf','search':'nomatch'},headers=self.auth)
        self.assertEqual(empty.status_code,200)
        self.assertIn('No entries match',PdfReader(io.BytesIO(empty.content)).pages[0].extract_text())

    def test_oversized_export_is_rejected_instead_of_silently_truncated(self):
        async def add():
            async with self.sessions() as db:
                for i in range(500):
                    db.add(CheckInLog(user_id='alice',raw_text='Synthetic overflow fixture',preprocessed_text='fixture',sentiment_tag='Neutral',vader_scores={}))
                await db.commit()
        asyncio.run(add())
        result = self.client.post('/api/v1/journal/export',json={'format':'csv'},headers=self.auth)
        self.assertEqual(result.status_code,413)


class PackagePipelineTests(unittest.TestCase):
    def test_real_vader_input_to_optional_recommendations_without_database(self):
        with MoodMentor() as mentor:
            result = mentor.analyze('I really appreciate the wonderful support from my team!')
            self.assertEqual(result['baseline']['polarity'],'Positive')
            self.assertTrue(result['recommendations'])
            self.assertFalse(result['saved']); self.assertIsNone(result['transformer'])
            for value in ['', ' '*3, '<p></p>', 'x'*10001]:
                with self.assertRaises(ValueError): mentor.analyze(value)

    def test_csv_jsonl_batch_and_cli_output(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'entries.csv'; path.write_text('text\n"A good day"\n"A difficult day"\n',encoding='utf-8')
            self.assertEqual(len(read_texts(path)),2)
            output = Path(folder)/'results.json'
            self.assertEqual(main(['batch','--input',str(path),'--output',str(output)]),0)
            self.assertEqual(len(json.loads(output.read_text())),2)
            for kind in ['csv','pdf']:
                target = Path(folder)/('results.'+kind)
                self.assertEqual(main(['batch','--input',str(path),'--format',kind,'--output',str(target)]),0)
                self.assertTrue(target.stat().st_size>100)

    def test_no_silent_mixed_fallback_or_invalid_dataset_success(self):
        with patch('app.nlp.emotion_engine.EmotionEngine._load',side_effect=RuntimeError('model unavailable')):
            with MoodMentor('mixed') as mentor:
                with self.assertRaisesRegex(RuntimeError,'model unavailable'):
                    mentor.analyze('A reflection')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'bad.csv';path.write_text('wrong\nhello\n')
            with self.assertRaises(ValueError):read_texts(path)
            path.write_text('text\n"A good day"\n')
            report = Path(folder)/'benchmark.json'
            self.assertEqual(main(['benchmark','--input',str(path),'--output',str(report)]),1)
            self.assertFalse(json.loads(report.read_text())['target_met'])


if __name__ == '__main__':
    unittest.main()
