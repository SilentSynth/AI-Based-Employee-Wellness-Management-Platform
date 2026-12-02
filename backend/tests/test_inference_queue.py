import unittest
import json
from threading import Event, Lock
import gc
import weakref

from app.nlp.inference_queue import InferenceQueue, InferenceBusy


class InferenceQueueTests(unittest.TestCase):
    def test_idle_worker_releases_input_references(self):
        class Input:
            pass
        value=Input()
        reference=weakref.ref(value)
        queue=InferenceQueue(lambda texts: [True for _ in texts],wait_ms=0)
        try:
            self.assertTrue(queue.submit(value).result(timeout=2))
            del value
            # Barrier: the worker completed cleanup of the previous batch.
            self.assertTrue(queue.submit('barrier').result(timeout=2))
            gc.collect()
            self.assertIsNone(reference())
        finally:
            queue.close()

    def test_numpy_scores_are_json_serializable_and_threshold_is_preserved(self):
        import numpy as np
        from app.nlp.emotion_engine import EmotionEngine
        from app.nlp.taxonomy import SIX_LABELS
        engine=EmotionEngine()
        engine.metadata={'base_model':'fixture','taxonomy':'workplace6','labels':SIX_LABELS,'threshold':.5}
        result=engine._format_prediction(np.array([.7,.2,.6,.1,.1,.05]),{})
        decoded=json.loads(json.dumps(result))
        self.assertEqual({r['label'] for r in decoded['emotions']},{'joy','anger'})
        self.assertTrue(all(type(r['selected']) is bool for r in decoded['scores']))

    def test_batches_keep_each_request_in_order_without_caching(self):
        calls = []
        def infer(texts):
            calls.append(texts)
            return [{'text':text} for text in texts]
        queue = InferenceQueue(infer, batch_size=5, wait_ms=40)
        try:
            futures = [queue.submit(text) for text in ['one','two','three','four','five']]
            self.assertEqual([f.result(timeout=2)['text'] for f in futures],
                             ['one','two','three','four','five'])
            self.assertEqual(calls, [['one','two','three','four','five']])
            self.assertEqual(queue.submit('one').result(timeout=2), {'text':'one'})
            self.assertEqual(len(calls), 2)
        finally:
            queue.close()

    def test_capacity_rejects_overload_and_only_one_forward_pass_runs(self):
        entered, release = Event(), Event()
        forward_lock = Lock()
        def infer(texts):
            self.assertTrue(forward_lock.acquire(blocking=False))
            try:
                entered.set()
                self.assertTrue(release.wait(2))
                return texts
            finally:
                forward_lock.release()
        queue = InferenceQueue(infer, batch_size=1, wait_ms=0, capacity=1)
        try:
            first=queue.submit('first')
            self.assertTrue(entered.wait(2))
            second=queue.submit('second')
            with self.assertRaises(InferenceBusy): queue.submit('overload')
            release.set()
            self.assertEqual(first.result(timeout=2), 'first')
            self.assertEqual(second.result(timeout=2), 'second')
        finally:
            release.set()
            queue.close()
        with self.assertRaises(InferenceBusy): queue.submit('closed')

    def test_failed_batch_does_not_kill_worker_or_mix_results(self):
        def infer(texts):
            if 'bad' in texts: raise ValueError('failure')
            return texts
        queue=InferenceQueue(infer, wait_ms=20)
        try:
            futures=[queue.submit('bad'),queue.submit('same batch')]
            for future in futures:
                with self.assertRaisesRegex(ValueError,'failure'): future.result(timeout=2)
            self.assertEqual(queue.submit('recovery').result(timeout=2),'recovery')
        finally:
            queue.close()

    def test_result_count_is_validated(self):
        queue=InferenceQueue(lambda texts: [],wait_ms=0)
        try:
            with self.assertRaisesRegex(RuntimeError,'length mismatch'):
                queue.submit('text').result(timeout=2)
        finally:
            queue.close()
