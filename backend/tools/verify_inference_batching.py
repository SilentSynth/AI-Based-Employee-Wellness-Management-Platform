"""Real-artifact regression check: batching must preserve scores and selected labels.

Synthetic inputs are software regression fixtures, never accuracy/pilot evidence.
Run from backend: python tools/verify_inference_batching.py
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.nlp.emotion_engine import EmotionEngine


def main():
    texts = [
        'I appreciate the progress our team made today.',
        'I feel worried about the deadline and frustrated by the delay.',
        'The meeting starts at ten in conference room three.',
        'I am furious about the betrayal, and heartbroken that I lost someone I trusted.',
        'I miss my friend deeply, and their absence leaves me feeling empty.',
        'I am not angry or frightened; I am genuinely happy with the outcome.',
        'I feel disgusted by the conditions, but relieved that somebody listened to us.',
        'I am scared of being threatened again, and angry that nobody intervened.',
        'Today I worked on the report. ' * 50,
        'I feel glad about today; I am worried about tomorrow; I am angry about the delay; '
        'I miss our old team; I feel disgusted by the mess; I have another meeting now.',
    ]
    engine = EmotionEngine()
    try:
        engine._load()
        reference = [engine._predict_batch([text])[0] for text in texts]
        with ThreadPoolExecutor(max_workers=5) as executor:
            actual = list(executor.map(engine.predict, texts))
        largest_delta = 0.0
        for expected, received in zip(reference, actual):
            left = {r['label']:r for r in expected['scores']}
            right = {r['label']:r for r in received['scores']}
            assert left.keys() == right.keys(), 'Label mapping changed'
            for label in left:
                a, b = left[label], right[label]
                largest_delta = max(largest_delta,abs(a['confidence']-b['confidence']))
                np.testing.assert_allclose(a['confidence'],b['confidence'],rtol=0,atol=1e-5)
                assert a['selected'] == b['selected'], 'Selected label changed'
                assert a.get('evidence',{}).get('text') == b.get('evidence',{}).get('text'), 'Clause owner changed'
            assert received['inference_ms'] > 0
            json.dumps(received)  # Native JSON scalars are required by the HTTP API.
        report = {'samples':len(texts),'concurrency':5,'max_score_delta':largest_delta,
                  'score_tolerance':1e-5,'selected_labels_and_clause_owners_unchanged':True,
                  'scope':'Synthetic software regression only; not an accuracy evaluation.'}
        target=Path('reports/milestone3/inference-equivalence.json')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
    finally:
        engine.close()


if __name__ == '__main__':
    main()
