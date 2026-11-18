import unittest
from unittest.mock import patch

import numpy as np

from app.nlp.clause_evidence import split_clauses, fuse_scores, contextual_probabilities
from app.nlp.taxonomy import SIX_LABELS


POLICY = {'version':1,'full_text_floor':.3,'clause_threshold':.85,'max_clauses':6}


class ClauseEvidenceTests(unittest.TestCase):
    def test_negation_scope_is_not_split_on_or(self):
        clauses = split_clauses("I am not angry or frightened; I am genuinely happy with the outcome.")
        self.assertEqual(len(clauses), 2)
        self.assertIn('not angry or frightened', clauses[0])

    def test_short_fragments_do_not_create_emotion_claims(self):
        self.assertEqual(split_clauses('I am happy and relieved.'), [])
        self.assertEqual(split_clauses('The meeting starts at ten in conference room three.'), [])

    def test_requires_both_full_context_support_and_strong_clause_evidence(self):
        full = np.array([[.04,.955,.375,.08,.02,.028]])
        local = np.array([[.99,.975,.873,.99,.99,.99]])
        fused, added = fuse_scores(full,local,SIX_LABELS,.5,POLICY)
        np.testing.assert_array_equal(added, [[False,False,True,False,False,False]])
        self.assertEqual(fused[0,1], full[0,1])
        self.assertEqual(fused[0,2], .873)
        self.assertEqual(fused[0,5], full[0,5])

    def test_shared_inference_retains_actual_supporting_clause(self):
        text = "I am furious about the betrayal, and heartbroken that I lost someone I trusted."
        full = np.array([[.04,.955,.375,.08,.02,.028]])
        clauses = split_clauses(text)
        with patch('app.nlp.clause_evidence.model_probabilities', side_effect=[full,
                    np.array([[.05,.11,.88,.1,.02,.03],[.03,.97,.06,.02,.01,.04]])]):
            values, evidence = contextual_probabilities(None,None,[text],
                {'taxonomy':'workplace6','labels':SIX_LABELS,'threshold':.5,'clause_evidence':POLICY})
        self.assertGreater(values[0,2], .5)
        self.assertGreater(values[0,1], .5)
        self.assertEqual(evidence[0]['anger']['text'], clauses[0])
        self.assertAlmostEqual(evidence[0]['anger']['full_text_score'], .375)

    def test_default_inference_is_unchanged(self):
        full = np.array([[.8,.1,.1,.1,.1,.1]])
        with patch('app.nlp.clause_evidence.model_probabilities', return_value=full) as mocked:
            values, evidence = contextual_probabilities(None,None,['input'],{'threshold':.5})
        self.assertEqual(mocked.call_count,1)
        np.testing.assert_array_equal(values,full)
        self.assertEqual(evidence,[{}])


if __name__ == '__main__':
    unittest.main()
