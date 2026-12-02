"""Software integration checks with an ephemeral DB and explicit model fixtures.

Model fixtures verify contracts, not model accuracy. No production data is used.
"""
import asyncio
import json
import tempfile
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.models.base import Base
from app.models.user import User
from app.models.emotion import EmotionLog
from app.models.checkin import CheckInLog
from app.models.recommendation import Recommendation, RecommendationFeedback, RecommendationComment, ProcessingReceipt
from app.core.database import get_db
from app.core.security import create_access_token, get_password_hash
from app.api.routes_auth import router as auth_router
from app.api.routes_emotions import router as emotion_router
from app.api.routes_checkin import router as checkin_router
from app.nlp.emotion_engine import emotion_engine, ModelUnavailable, LABELS
from ml.data import assert_disjoint, read_rows
from ml.metrics import multilabel_metrics

MODEL_FIXTURE = {"model": "TEST FIXTURE", "threshold": 0.5,
                 "scores": [{"label": "joy", "confidence": .8, "selected": True},
                            {"label": "fear", "confidence": .7, "selected": True}],
                 "emotions": [{"label": "joy", "confidence": .8}, {"label": "fear", "confidence": .7}],
                 "inference_ms": 1, "uncertain": False, "notice": "Test fixture"}


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        cls.sessions = async_sessionmaker(cls.engine, expire_on_commit=False)
        async def initialize():
            async with cls.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        asyncio.run(initialize())
        cls.app = FastAPI()
        for router in [auth_router, emotion_router, checkin_router]:
            cls.app.include_router(router, prefix="/api/v1")
        async def override_db():
            async with cls.sessions() as session:
                yield session
        cls.app.dependency_overrides[get_db] = override_db
        cls.client = TestClient(cls.app)
        cls.password_hash = get_password_hash("test-password")

    def setUp(self):
        async def reset():
            async with self.sessions() as db:
                for model in [RecommendationComment, RecommendationFeedback, ProcessingReceipt, Recommendation, EmotionLog, CheckInLog, User]:
                    await db.execute(delete(model))
                db.add_all([User(id="alice", email="alice@example.org", hashed_password=self.password_hash, role="employee"),
                            User(id="bob", email="bob@example.org", hashed_password=self.password_hash, role="employee")])
                await db.commit()
        asyncio.run(reset())
        self.headers = {"Authorization": f"Bearer {create_access_token('alice')}"}

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        asyncio.run(cls.engine.dispose())

    def post(self, **changes):
        payload = {"text": "I feel joy and worry.", **changes}
        return self.client.post("/api/v1/emotions/analyze", json=payload, headers=self.headers)

    def test_authentication_required(self):
        self.assertEqual(self.client.post("/api/v1/emotions/analyze", json={"text": "hello"}).status_code, 401)

    def test_input_validation_and_submission_without_checkbox(self):
        self.assertEqual(self.post(text=" <p> </p> ").status_code, 422)
        self.assertEqual(self.post(text="x" * 10001).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/checkin/text", json={"text": "hello"}, headers=self.headers).status_code, 201)
        self.assertEqual(self.client.post("/api/v1/checkin/upload", files={"file": ("note.txt", b"hello")}, headers=self.headers).status_code, 201)

    def test_model_unavailable_returns_baseline_without_saving(self):
        with patch.object(emotion_engine, "predict", side_effect=ModelUnavailable("Configure model then retry")):
            response = self.post(save=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("baseline", response.json())
        self.assertIsNone(response.json()["transformer"])
        self.assertFalse(response.json()["saved"])
        self.assertEqual(self.client.get("/api/v1/emotions/history", headers=self.headers).json(), [])

    def test_opt_out_does_not_persist(self):
        with patch.object(emotion_engine, "predict", return_value=MODEL_FIXTURE):
            result = self.post().json()
        self.assertEqual(len(result["transformer"]["emotions"]), 2)
        self.assertFalse(result["saved"])
        self.assertEqual(self.client.get("/api/v1/emotions/history", headers=self.headers).json(), [])

    def test_save_history_and_delete_are_user_scoped(self):
        with patch.object(emotion_engine, "predict", return_value=MODEL_FIXTURE):
            self.assertTrue(self.post(save=True).json()["saved"])
            bob = {"Authorization": f"Bearer {create_access_token('bob')}"}
            self.client.post("/api/v1/emotions/analyze", json={"text": "Bob feels joy", "save": True}, headers=bob)
        self.assertEqual(len(self.client.get("/api/v1/emotions/history", headers=self.headers).json()), 1)
        self.assertEqual(self.client.delete("/api/v1/emotions/history", headers=self.headers).status_code, 204)
        self.assertEqual(self.client.get("/api/v1/emotions/history", headers=self.headers).json(), [])
        self.assertEqual(len(self.client.get("/api/v1/emotions/history", headers=bob).json()), 1)

    def test_baseline_submission_and_user_scoped_deletion(self):
        bob = {"Authorization": f"Bearer {create_access_token('bob')}"}
        for headers in [self.headers, bob]:
            response = self.client.post("/api/v1/checkin/text", json={"text": "I love our supportive team!"}, headers=headers)
            self.assertEqual(response.status_code, 201)
        self.assertEqual(self.client.delete("/api/v1/checkin/history", headers=self.headers).status_code, 204)
        async def remaining():
            async with self.sessions() as db:
                return [r.user_id for r in (await db.execute(select(CheckInLog))).scalars().all()]
        self.assertEqual(asyncio.run(remaining()), ["bob"])

    def test_status_reports_six_category_model(self):
        from app.nlp.taxonomy import SIX_LABELS
        metadata = {"base_model": "TEST SIX CATEGORY FIXTURE", "taxonomy": "workplace6", "labels": SIX_LABELS}
        with patch.object(emotion_engine, "_load"), patch.object(emotion_engine, "metadata", metadata):
            response = self.client.get("/api/v1/emotions/status", headers=self.headers)
        self.assertTrue(response.json()["available"])
        self.assertEqual(response.json()["labels"], SIX_LABELS)

    def stored_counts(self):
        async def count():
            async with self.sessions() as db:
                journal = (await db.execute(select(CheckInLog))).scalars().all()
                emotions = (await db.execute(select(EmotionLog))).scalars().all()
                return len(journal), len(emotions)
        return asyncio.run(count())

    def test_vader_only_returns_current_result_without_loading_model(self):
        with patch.object(emotion_engine, 'predict', side_effect=AssertionError('VADER must not run the transformer')):
            result = self.post(mode='vader', text='I love this wonderful day!', save=False).json()
            self.assertEqual(result['baseline']['polarity'], 'Positive')
            self.assertGreater(result['baseline']['scores']['compound'], 0)
            self.assertIsNone(result['transformer'])
            self.assertEqual(self.stored_counts(), (0, 0))
            result = self.post(mode='vader', save=True).json()
        self.assertTrue(result['saved'])
        self.assertEqual(self.stored_counts(), (1, 0))

    def test_mixed_analysis_saves_one_journal_entry_and_linked_emotion_result(self):
        with patch.object(emotion_engine, 'predict', return_value=MODEL_FIXTURE):
            result = self.post(mode='mixed', save=True).json()
        self.assertEqual(self.stored_counts(), (1, 1))
        history = self.client.get('/api/v1/emotions/history', headers=self.headers).json()
        self.assertEqual(history[0]['prediction']['journal_id'], result['journal_id'])
        self.assertEqual(len(result['transformer']['emotions']), 2)

    def test_document_analysis_respects_mode_and_optional_saving(self):
        with patch.object(emotion_engine, 'predict', side_effect=AssertionError('VADER only')):
            response = self.client.post('/api/v1/emotions/upload', files={'file': ('note.txt', b'I love my team!')},
                                        data={'mode': 'vader', 'save': 'false'}, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['source_filename'], 'note.txt')
        self.assertFalse(response.json()['saved'])
        self.assertEqual(self.stored_counts(), (0, 0))
        with patch.object(emotion_engine, 'predict', return_value=MODEL_FIXTURE):
            response = self.client.post('/api/v1/emotions/upload', files={'file': ('note.txt', b'I love my team!')},
                                        data={'mode': 'mixed', 'save': 'true'}, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.stored_counts(), (1, 1))
        self.assertEqual(self.client.post('/api/v1/emotions/upload', files={'file': ('note.exe', b'x')}, headers=self.headers).status_code, 400)
        self.assertEqual(self.post(mode='invalid').status_code, 422)

    def test_deleting_mixed_results_removes_only_owned_linked_journal_entries(self):
        self.post(mode='vader', save=True)
        bob = {'Authorization': f"Bearer {create_access_token('bob')}"}
        with patch.object(emotion_engine, 'predict', return_value=MODEL_FIXTURE):
            self.post(mode='mixed', save=True)
            self.client.post('/api/v1/emotions/analyze', json={'text': 'Bob reflection', 'save': True}, headers=bob)
        self.assertEqual(self.stored_counts(), (3, 2))
        self.client.delete('/api/v1/emotions/history', headers=self.headers)
        self.assertEqual(self.stored_counts(), (2, 1))
        self.client.delete('/api/v1/checkin/history', headers=self.headers)
        self.assertEqual(self.stored_counts(), (1, 1))
        self.assertEqual(len(self.client.get('/api/v1/emotions/history', headers=bob).json()), 1)

    def test_deleting_journal_also_removes_owned_mixed_results(self):
        with patch.object(emotion_engine, 'predict', return_value=MODEL_FIXTURE):
            self.post(save=True)
        self.client.delete('/api/v1/checkin/history', headers=self.headers)
        self.assertEqual(self.stored_counts(), (0, 0))

    def test_status_recovery_contract(self):
        with patch.object(emotion_engine, "_load", side_effect=ModelUnavailable("Retry after configuring model")):
            response = self.client.get("/api/v1/emotions/status", headers=self.headers)
        self.assertFalse(response.json()["available"])
        self.assertGreaterEqual(len(response.json()["labels"]), 6)

    def test_login_register_and_profile_contract(self):
        response = self.client.post("/api/v1/auth/login", json={"email": "alice@example.org", "password": "test-password"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["id"], "alice")
        self.assertEqual(self.client.get("/api/v1/auth/me", headers=self.headers).json()["email"], "alice@example.org")
        response = self.client.post("/api/v1/auth/register", json={"email": "new@example.org", "password": "test-password"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["user"]["email"], "new@example.org")
        self.assertNotIn("hashed_password", response.json()["user"])
        self.assertEqual(self.client.post("/api/v1/auth/register", json={"email": "bad@example.org", "password": "short"}).status_code, 422)


class EvaluationTests(unittest.TestCase):
    def test_semeval_preparation_excludes_neutral(self):
        from ml.prepare import main
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "semeval.tsv"
            source.write_text("ID\tTweet\tIntensity Class\n1\tbad\t-3: very negative\n2\troutine\t0: neutral\n3\tgood\t2: positive\n", encoding="utf-8")
            out = Path(folder) / "prepared"
            with patch.object(sys, "argv", ["prepare", "semeval", "--input", str(source), "--output", str(out)]):
                main()
            rows = [json.loads(line) for line in (out / "evaluation.jsonl").read_text().splitlines()]
            self.assertEqual([r["polarity"] for r in rows], ["Negative", "Positive"])

    def test_isear_projection_is_explicit(self):
        from ml.prepare import main
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "isear.csv"
            source.write_text("text,emotion\nI feel shame,shame\nI feel guilt,guilt\n", encoding="utf-8")
            out = Path(folder) / "prepared"
            with patch.object(sys, "argv", ["prepare", "isear", "--input", str(source), "--output", str(out)]):
                main()
            self.assertEqual([r["labels"] for r in read_rows(out / "evaluation.jsonl")], [["embarrassment"], ["remorse"]])

    def test_unrun_benchmarks_are_pending(self):
        from ml.compare import main
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "comparison.md"
            with patch.object(sys, "argv", ["compare", "--reports", folder, "--output", str(out)]):
                main()
            self.assertEqual(out.read_text(encoding="utf-8").count("Pending: not run"), 8)

    def test_normalized_leakage_rejected(self):
        with self.assertRaisesRegex(ValueError, "Leakage"):
            assert_disjoint({"train": [{"text": "Hello  WORLD"}], "test": [{"text": "hello world"}]})

    def test_rare_class_failure_is_visible_in_macro_f1(self):
        result = multilabel_metrics([[1, 0], [1, 0], [0, 1]], [[.9, .1], [.8, .1], [.8, .1]], ["joy", "fear"])
        self.assertEqual(result["per_class"]["fear"]["f1"], 0)
        self.assertAlmostEqual(result["macro_f1"], .4)
        self.assertEqual(result["per_class"]["fear"]["confusion_matrix_tn_fp_fn_tp"], [[2, 0], [1, 0]])

    def test_all_28_labels_and_empty_predictions(self):
        result = multilabel_metrics([[1] + [0] * 27], [[.1] * 28], LABELS)
        self.assertEqual(len(result["per_class"]), 28)
        self.assertEqual(result["macro_f1"], 0)

    def test_dataset_schema_rejects_unknown_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.jsonl"
            path.write_text(json.dumps({"text": "hello", "labels": ["invented"]}), encoding="utf-8")
            with self.assertRaises(ValueError):
                read_rows(path)


if __name__ == "__main__":
    unittest.main()
