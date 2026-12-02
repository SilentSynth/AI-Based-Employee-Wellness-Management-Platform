"""End-to-end service contracts; model fixtures never count as benchmark/pilot evidence."""
import asyncio
import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.api.routes_auth import router as auth_router
from app.api.routes_emotions import router as emotion_router
from app.api.routes_recommendations import router as recommendation_router
from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.models.base import Base
from app.models.user import User
from app.models.checkin import CheckInLog
from app.models.emotion import EmotionLog
from app.models.recommendation import Recommendation, RecommendationFeedback, RecommendationComment, ProcessingReceipt
from app.nlp.emotion_engine import emotion_engine, ModelUnavailable, InferenceBusy
from app.services.recommendations import build_suggestions, support_notice

MODELS=[RecommendationComment,RecommendationFeedback,ProcessingReceipt,Recommendation,EmotionLog,CheckInLog,User]
MIXED={'model':'TEST FIXTURE','emotions':[{'label':'fear','confidence':.9},{'label':'anger','confidence':.8}],
       'scores':[{'label':'fear','confidence':.9,'selected':True},{'label':'anger','confidence':.8,'selected':True}],
       'threshold':.5,'inference_ms':1,'labels':['fear','anger']}


class Milestone3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url=os.getenv('M3_TEST_DATABASE_URL','sqlite+aiosqlite:///:memory:')
        if not url.startswith('sqlite') and not (make_url(url).database or '').startswith('moodmentor_m3_test_'):
            raise ValueError('PostgreSQL integration requires a dedicated moodmentor_m3_test_* database')
        # Test setup and TestClient use different event loops; asyncpg connections
        # cannot cross those loops. Production keeps its pool on one server loop.
        cls.engine=create_async_engine(url,**({'poolclass':NullPool} if not url.startswith('sqlite') else {}))
        cls.sessions=async_sessionmaker(cls.engine,expire_on_commit=False)
        async def initialize():
            async with cls.engine.begin() as connection: await connection.run_sync(Base.metadata.create_all)
        asyncio.run(initialize())
        cls.app=FastAPI()
        for router in [auth_router,emotion_router,recommendation_router]: cls.app.include_router(router,prefix='/api/v1')
        async def database():
            async with cls.sessions() as db: yield db
        cls.app.dependency_overrides[get_db]=database
        cls.client=TestClient(cls.app)
        cls.password=get_password_hash('test-password')

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        asyncio.run(cls.engine.dispose())

    def setUp(self):
        async def reset():
            async with self.sessions() as db:
                for model in MODELS: await db.execute(delete(model))
                for name in ['alice','bob']: db.add(User(id=name,email=f'{name}@example.org',hashed_password=self.password,role='employee'))
                await db.commit()
        asyncio.run(reset())
        self.headers={'Authorization':f"Bearer {create_access_token('alice')}"}
        self.bob={'Authorization':f"Bearer {create_access_token('bob')}"}

    def post(self, headers=None, **changes):
        payload={'text':'I feel frightened and angry about this situation.','mode':'mixed','save':True,'notice_version':'wellness-v1',**changes}
        with patch.object(emotion_engine,'predict',return_value=MIXED):
            response=self.client.post('/api/v1/analyze',json=payload,headers=headers or self.headers)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def rows(self, model):
        async def fetch():
            async with self.sessions() as db: return list((await db.execute(select(model))).scalars())
        return asyncio.run(fetch())

    def stats(self,headers=None):
        return self.client.get('/api/v1/recommendations/analytics',headers=headers or self.headers).json()

    def test_saved_mixed_flow_and_notice_receipt(self):
        result=self.post()
        self.assertEqual(len(self.rows(CheckInLog)),1)
        self.assertEqual(len(self.rows(EmotionLog)),1)
        self.assertEqual(len(self.rows(ProcessingReceipt)),1)
        self.assertEqual(self.rows(ProcessingReceipt)[0].notice_version,'wellness-v1')
        self.assertGreaterEqual(len(result['recommendations']),2)
        tags={tag for row in result['recommendations'] for tag in row['emotion_tags']}
        self.assertTrue({'fear','anger'} <= tags)
        self.assertTrue(all(row['feedback_available'] and row['analysis_id']==result['journal_id'] for row in result['recommendations']))

    def test_temporary_analysis_and_preview_do_not_persist_any_records(self):
        result=self.post(save=False)
        self.assertFalse(result['saved'])
        self.assertTrue(all(not row['feedback_available'] and row['id'] is None for row in result['recommendations']))
        response=self.client.post('/api/v1/recommend',json={'text':'A routine meeting at ten.','mode':'vader'},headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        for model in MODELS[:-1]: self.assertEqual(len(self.rows(model)),0,model.__name__)

    def test_feedback_is_idempotent_changes_are_audited_and_denominator_is_unique(self):
        rows=self.post()['recommendations']
        def decide(i,decision):
            response=self.client.post(f"/api/v1/recommendations/{rows[i]['id']}/feedback",json={'decision':decision},headers=self.headers)
            self.assertEqual(response.status_code,200,response.text)
        decide(0,'accepted'); decide(0,'accepted'); decide(1,'rejected')
        stats=self.stats()
        self.assertEqual(stats['acceptance_rate'],.5)
        self.assertEqual(stats['decided'],2)
        self.assertEqual(stats['feedback_events'],2)
        self.assertEqual(stats['pending'],len(rows)-2)
        decide(0,'rejected')
        self.assertEqual(self.stats()['acceptance_rate'],0)
        self.assertEqual(self.stats()['feedback_events'],3)

    def test_owner_scope_for_recommendations_feedback_history_and_analytics(self):
        result=self.post(); rid=result['recommendations'][0]['id']
        self.assertEqual(self.client.post('/api/v1/recommend',json={'analysis_id':result['journal_id']},headers=self.bob).status_code,404)
        self.assertEqual(self.client.post(f'/api/v1/recommendations/{rid}/feedback',json={'decision':'accepted'},headers=self.bob).status_code,404)
        self.assertEqual(self.client.get('/api/v1/history',headers=self.bob).json(),[])
        self.assertEqual(self.client.get('/api/v1/recommendations/history',headers=self.bob).json(),[])
        self.assertIsNone(self.stats(self.bob)['acceptance_rate'])

    def test_unselect_feedback_restores_pending_and_updates_history_and_analytics(self):
        rows=self.post()['recommendations']
        path=f"/api/v1/recommendations/{rows[0]['id']}/feedback"
        for choice in ['accepted','rejected']:
            selected=self.client.post(path,json={'decision':choice},headers=self.headers)
            self.assertEqual(selected.status_code,200,selected.text)
            self.assertEqual(self.stats()['decided'],1)
            cleared=self.client.post(path,json={'decision':'pending'},headers=self.headers)
            self.assertEqual(cleared.status_code,200,cleared.text)
            self.assertEqual(cleared.json()['decision'],'pending')
            self.assertIsNone(cleared.json()['decision_at'])
            stats=self.stats()
            self.assertEqual(stats['decided'],0)
            self.assertEqual(stats['pending'],len(rows))
            self.assertIsNone(stats['acceptance_rate'])
            self.assertEqual(stats['daily'],[])
        self.assertEqual(self.stats()['feedback_events'],4)
        self.client.post(path,json={'decision':'pending'},headers=self.headers)
        self.assertEqual(self.stats()['feedback_events'],4)  # Repeated clear is a no-op.
        history=self.client.get('/api/v1/recommendations/history',headers=self.headers).json()
        self.assertEqual(next(r for r in history if r['id']==rows[0]['id'])['decision'],'pending')
        self.assertEqual(self.client.post(path,json={'decision':'pending'},headers=self.bob).status_code,404)

    def test_repeat_generation_keeps_existing_decisions(self):
        result=self.post(); rid=result['recommendations'][0]['id']
        self.client.post(f'/api/v1/recommendations/{rid}/feedback',json={'decision':'accepted'},headers=self.headers)
        repeat=self.client.post('/api/v1/recommend',json={'analysis_id':result['journal_id']},headers=self.headers)
        self.assertEqual(repeat.status_code,200,repeat.text)
        self.assertEqual(len(self.rows(Recommendation)),len(result['recommendations']))
        self.assertTrue(any(row['id']==rid and row['decision']=='accepted' for row in repeat.json()['recommendations']))

    def test_delete_all_history_removes_linked_data_and_preserves_other_user(self):
        alice=self.post(); bob=self.post(headers=self.bob)
        for rows,headers in [(alice['recommendations'],self.headers),(bob['recommendations'],self.bob)]:
            self.client.post(f"/api/v1/recommendations/{rows[0]['id']}/feedback",json={'decision':'accepted'},headers=headers)
        response=self.client.delete('/api/v1/history',headers=self.headers)
        self.assertEqual(response.status_code,204,response.text)
        for model in MODELS[:-1]:
            remaining=self.rows(model)
            self.assertTrue(all(row.user_id=='bob' for row in remaining),model.__name__)
        self.assertEqual(self.stats()['issued'],0)
        self.assertGreater(self.stats(self.bob)['issued'],0)

    def test_delete_mixed_history_preserves_unrelated_vader_journal(self):
        self.post(); vader=self.post(mode='vader')
        self.client.delete('/api/v1/emotions/history',headers=self.headers)
        self.assertEqual([r.id for r in self.rows(CheckInLog)],[vader['journal_id']])
        self.assertTrue(all(r.analysis_id==vader['journal_id'] for r in self.rows(Recommendation)))
        self.assertEqual(len(self.rows(ProcessingReceipt)),1)

    def test_urgent_wording_keeps_human_support_available_when_model_fails(self):
        with patch.object(emotion_engine,'predict',side_effect=ModelUnavailable('Fixture unavailable')):
            response=self.client.post('/api/v1/analyze',json={'text':'I want to hurt myself','mode':'mixed','save':True},headers=self.headers)
        self.assertEqual(response.status_code,200)
        result=response.json()
        self.assertFalse(result['saved'])
        self.assertEqual(result['safety']['priority'],'human_support')
        self.assertEqual([r['catalog_key'] for r in result['recommendations']],['human-support'])
        self.assertEqual(self.stats()['issued'],0)
        self.assertIsNone(support_notice('I do not want to hurt myself.'))
        self.assertIsNone(support_notice('This homework is killing me.'))

    def test_inference_overload_is_retryable_and_never_saves_partial_results(self):
        with patch.object(emotion_engine,'predict',side_effect=InferenceBusy('Please retry shortly')):
            response=self.client.post('/api/v1/analyze',json={'text':'I feel worried about tomorrow.',
                'mode':'mixed','save':True},headers=self.headers)
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.headers['Retry-After'],'1')
        for model in MODELS[:-1]: self.assertEqual(len(self.rows(model)),0,model.__name__)

    def test_validation_authentication_and_oauth_docs_token(self):
        for path in ['/api/v1/history','/api/v1/recommendations/history','/api/v1/recommendations/analytics']:
            self.assertEqual(self.client.get(path).status_code,401)
        self.assertEqual(self.client.post('/api/v1/recommend',json={'text':'hi'}).status_code,401)
        self.assertEqual(self.client.post('/api/v1/recommend',json={'text':'hi','analysis_id':'x'},headers=self.headers).status_code,422)
        self.assertEqual(self.client.get('/api/v1/history?limit=0',headers=self.headers).status_code,422)
        self.assertEqual(self.client.post('/api/v1/analyze',json={'text':'hello','notice_version':'unknown'},headers=self.headers).status_code,422)
        token=self.client.post('/api/v1/auth/token',data={'username':'alice@example.org','password':'test-password'})
        self.assertEqual(token.status_code,200,token.text)
        self.assertIn('access_token',token.json())
        self.assertEqual(self.client.post('/api/v1/auth/token',data={'username':'bad','password':'x'}).status_code,401)

    def test_saved_document_returns_recommendations_and_receipt(self):
        response=self.client.post('/api/v1/emotions/upload',files={'file':('note.txt',b'I appreciate our progress.')},
            data={'mode':'vader','save':'true','notice_version':'wellness-v1'},headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        self.assertTrue(response.json()['recommendations'])
        self.assertEqual(len(self.rows(ProcessingReceipt)),1)
        self.assertEqual(len(self.client.get('/api/v1/history',headers=self.headers).json()),1)

    def test_optimism_model_labels_and_suggestions_persist(self):
        labels=['joy','sadness','anger','fear','disgust','optimism']
        prediction={**MIXED,'taxonomy':'semeval6_optimism','labels':labels,
            'scores':[{'label':label,'confidence':.9 if label=='optimism' else .1,'selected':label=='optimism'} for label in labels],
            'emotions':[{'label':'optimism','confidence':.9,'selected':True}]}
        with patch.object(emotion_engine,'predict',return_value=prediction):
            response=self.client.post('/api/v1/analyze',json={'text':'I am hopeful that things will improve.',
                'mode':'mixed','save':True},headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        result=response.json()
        self.assertEqual(result['transformer']['labels'],labels)
        self.assertTrue(any('optimism' in row['emotion_tags'] for row in result['recommendations']))
        self.assertEqual(self.rows(EmotionLog)[0].prediction['transformer']['labels'],labels)

    def test_written_feedback_save_edit_clear_and_decision_are_independent(self):
        analysis=self.post(); rid=analysis['recommendations'][0]['id']
        path=f'/api/v1/recommendations/{rid}/comment'
        def comment(text):
            response=self.client.post(path,json={'comment':text},headers=self.headers)
            self.assertEqual(response.status_code,200,response.text)
            return response.json()
        first=comment('  A useful reminder.\nPlease add more practical examples.  ')
        self.assertEqual(first['feedback_comment'],'A useful reminder.\nPlease add more practical examples.')
        self.assertEqual(first['decision'],'pending')
        self.assertEqual(self.stats()['decided'],0)
        self.assertEqual(self.stats()['feedback_events'],0)
        again=comment(first['feedback_comment'])
        self.assertEqual(again['feedback_comment_updated_at'],first['feedback_comment_updated_at'])
        changed=comment('I tried this and found it helpful.')
        self.assertEqual(len(self.rows(RecommendationComment)),1)
        self.assertEqual(changed['feedback_comment'],'I tried this and found it helpful.')
        decided=self.client.post(f'/api/v1/recommendations/{rid}/feedback',json={'decision':'accepted'},headers=self.headers)
        self.assertEqual(decided.json()['feedback_comment'],changed['feedback_comment'])
        regenerated=self.client.post('/api/v1/recommend',json={'analysis_id':analysis['analysis_id']},headers=self.headers).json()
        self.assertEqual(next(c for c in regenerated['recommendations'] if c['id']==rid)['feedback_comment'],changed['feedback_comment'])
        history=self.client.get('/api/v1/history',headers=self.headers).json()
        self.assertEqual(next(c for c in history[0]['recommendations'] if c['id']==rid)['feedback_comment'],changed['feedback_comment'])
        cleared=comment('   ')
        self.assertEqual(cleared['feedback_comment'],'')
        self.assertIsNone(cleared['feedback_comment_updated_at'])
        self.assertEqual(cleared['decision'],'accepted')
        self.assertEqual(len(self.rows(RecommendationComment)),0)
        self.assertEqual(self.stats()['feedback_events'],1)

    def test_written_feedback_validation_and_owner_isolation(self):
        rid=self.post()['recommendations'][0]['id'];path=f'/api/v1/recommendations/{rid}/comment'
        self.assertEqual(self.client.post(path,json={'comment':'private'}).status_code,401)
        self.assertEqual(self.client.post(path,json={'comment':'private'},headers=self.bob).status_code,404)
        for payload in [{'comment':'x'*1001},{'comment':'bad\x00text'},{'comment':None},{}]:
            self.assertEqual(self.client.post(path,json=payload,headers=self.headers).status_code,422)
        self.assertEqual(len(self.rows(RecommendationComment)),0)
        self.client.post(path,json={'comment':'Private account feedback.'},headers=self.headers)
        self.assertEqual(self.client.get('/api/v1/recommendations/history',headers=self.bob).json(),[])

    def test_history_deletion_removes_comments_only_for_owner(self):
        for headers in [self.headers,self.bob]:
            rid=self.post(headers=headers)['recommendations'][0]['id']
            self.client.post(f'/api/v1/recommendations/{rid}/comment',json={'comment':'My private feedback'},headers=headers)
        self.assertEqual(len(self.rows(RecommendationComment)),2)
        self.client.delete('/api/v1/history',headers=self.headers)
        self.assertEqual([c.user_id for c in self.rows(RecommendationComment)],['bob'])


    def test_journal_detail_returns_saved_analysis_and_feedback_only_for_owner(self):
        saved = self.post()
        other = self.post(headers=self.bob)
        rid = saved['recommendations'][0]['id']
        self.client.post(f'/api/v1/recommendations/{rid}/comment', json={'comment':'My saved note'}, headers=self.headers)
        path = f"/api/v1/history/{saved['analysis_id']}"
        before = {model:len(self.rows(model)) for model in MODELS}
        with patch.object(emotion_engine, 'predict', side_effect=AssertionError('History must not run inference')):
            response = self.client.get(path, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['analysis_id'], saved['analysis_id'])
        self.assertEqual(data['text'], 'I feel frightened and angry about this situation.')
        self.assertEqual(data['transformer'], saved['transformer'])
        self.assertEqual(data['vader_scores'], saved['baseline']['scores'])
        self.assertEqual(data['source_type'], 'direct_text')
        self.assertEqual(next(c for c in data['recommendations'] if c['id'] == rid)['feedback_comment'], 'My saved note')
        self.assertEqual(self.client.get(path, headers=self.bob).status_code, 404)
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertEqual(self.client.get(f"/api/v1/history/{other['analysis_id']}", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.get('/api/v1/history/missing', headers=self.headers).status_code, 404)
        self.assertEqual({model:len(self.rows(model)) for model in MODELS}, before)

    def test_journal_detail_does_not_match_identical_text_or_invent_emotions(self):
        mixed = self.post()
        vader = self.post(mode='vader')  # Identical reflection text, separate journal IDs.
        first = self.client.get(f"/api/v1/history/{mixed['analysis_id']}", headers=self.headers).json()
        second = self.client.get(f"/api/v1/history/{vader['analysis_id']}", headers=self.headers).json()
        self.assertIsNotNone(first['transformer'])
        self.assertIsNone(second['transformer'])
        self.assertTrue(all(row['analysis_id'] == vader['analysis_id'] for row in second['recommendations']))

    def test_account_deletion_removes_all_owned_data_and_revokes_tokens(self):
        for headers in [self.headers, self.bob]:
            result = self.post(headers=headers)
            rid = result['recommendations'][0]['id']
            self.client.post(f'/api/v1/recommendations/{rid}/feedback', json={'decision':'accepted'}, headers=headers)
            self.client.post(f'/api/v1/recommendations/{rid}/comment', json={'comment':'Private feedback'}, headers=headers)
        response = self.client.request('DELETE', '/api/v1/auth/me', json={'password':'test-password'}, headers=self.headers)
        self.assertEqual(response.status_code, 204, response.text)
        self.assertEqual(response.content, b'')
        self.assertEqual([user.id for user in self.rows(User)], ['bob'])
        for model in MODELS[:-1]:
            self.assertTrue(self.rows(model), model.__name__)
            self.assertTrue(all(row.user_id == 'bob' for row in self.rows(model)), model.__name__)
        self.assertEqual(self.client.get('/api/v1/auth/me', headers=self.headers).status_code, 401)
        self.assertEqual(self.client.get('/api/v1/history', headers=self.headers).status_code, 401)
        self.assertEqual(self.client.post('/api/v1/auth/login', json={'email':'alice@example.org','password':'test-password'}).status_code, 401)
        registered = self.client.post('/api/v1/auth/register', json={'email':'alice@example.org','password':'new-password'})
        self.assertEqual(registered.status_code, 201)
        self.assertNotEqual(registered.json()['user']['id'], 'alice')
        self.assertEqual(self.client.get('/api/v1/auth/me', headers=self.headers).status_code, 401)

    def test_account_deletion_requires_authentication_and_correct_password(self):
        self.post()
        before = {model: len(self.rows(model)) for model in MODELS}
        self.assertEqual(self.client.request('DELETE', '/api/v1/auth/me', json={'password':'test-password'}).status_code, 401)
        self.assertEqual(self.client.request('DELETE', '/api/v1/auth/me', json={'password':'wrong-password'}, headers=self.headers).status_code, 403)
        for payload in [{}, {'password':''}, {'password':None}, {'password':'x'*73}]:
            self.assertEqual(self.client.request('DELETE', '/api/v1/auth/me', json=payload, headers=self.headers).status_code, 422)
        self.assertEqual({model: len(self.rows(model)) for model in MODELS}, before)

    def test_account_deletion_rolls_back_when_cleanup_fails(self):
        self.post()
        before = {model: len(self.rows(model)) for model in MODELS}
        original = AsyncSession.execute
        async def failing_execute(session, statement, *args, **kwargs):
            if getattr(statement, 'is_delete', False) and statement.table.name == 'emotion_logs':
                raise RuntimeError('Simulated cleanup failure')
            return await original(session, statement, *args, **kwargs)
        with patch('sqlalchemy.ext.asyncio.AsyncSession.execute', failing_execute):
            with self.assertRaisesRegex(RuntimeError, 'Simulated cleanup failure'):
                self.client.request('DELETE', '/api/v1/auth/me', json={'password':'test-password'}, headers=self.headers)
        self.assertEqual({model: len(self.rows(model)) for model in MODELS}, before)


if __name__=='__main__': unittest.main()
