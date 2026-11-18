import unittest

import numpy as np
from scipy.special import expit, logit

from ml.refit_heads import select_head
from ml.refit_report import compare


class HeadSelectionTests(unittest.TestCase):
    def test_keeps_original_when_candidates_do_not_improve(self):
        y = np.array([1, 1, 0, 0])
        result = select_head(y, [
            {'name': 'original', 'probabilities': np.array([.8, .9, .1, .2])},
            {'name': 'candidate', 'probabilities': np.array([.6, .7, .2, .3])},
        ])
        self.assertEqual(result['index'], 0)
        self.assertEqual(result['threshold'], .5)

    def test_selects_improvement_and_preserves_two_simultaneous_emotions(self):
        truth = np.array([[1, 1], [1, 0], [0, 1], [0, 0]])
        baseline = np.full((4, 2), .1)
        candidate = np.where(truth, .8, .2)
        predictions = []
        for i in range(2):
            result = select_head(truth[:, i], [
                {'name': 'original', 'probabilities': baseline[:, i]},
                {'name': 'candidate', 'probabilities': candidate[:, i]},
            ])
            self.assertEqual(result['index'], 1)
            predictions.append(candidate[:, i] >= result['threshold'])
        np.testing.assert_array_equal(np.asarray(predictions).T, truth)

    def test_threshold_bias_export_preserves_decisions(self):
        logits = np.array([-6., -2., -.7, .2, 2., 5.])
        for threshold in [.1, .35, .5, .8]:
            np.testing.assert_array_equal(expit(logits) >= threshold,
                                          expit(logits - logit(threshold)) >= .5)

    def test_minimum_gain_can_reject_marginal_validation_changes(self):
        result = select_head(np.array([1, 1, 0, 0]), [
            {'name': 'original', 'probabilities': np.array([.8, .4, .3, .2])},
            {'name': 'candidate', 'probabilities': np.array([.8, .9, .1, .2])},
        ], minimum_gain=1.)
        self.assertEqual(result['name'], 'original')
        self.assertEqual(result['threshold'], .5)

    def test_comparison_rejects_reordered_or_different_test_data(self):
        baseline = {'metadata': {'checkpoint_sha256': 'parent', 'data_sha256': 'same'},
                    'labels': np.array(['a', 'b']), 'text_hashes': np.array(['x', 'y']),
                    'truth': np.array([[1, 0], [0, 1]]),
                    'probabilities': np.array([[.8, .2], [.2, .8]])}
        candidate = {**baseline, 'metadata': {'data_sha256': 'different'}}
        with self.assertRaises(ValueError):
            compare(baseline, candidate, {'parent_checkpoint_sha256': 'parent'})
        candidate = {**baseline, 'text_hashes': np.array(['y', 'x'])}
        with self.assertRaises(ValueError):
            compare(baseline, candidate, {'parent_checkpoint_sha256': 'parent'})


if __name__ == '__main__':
    unittest.main()
