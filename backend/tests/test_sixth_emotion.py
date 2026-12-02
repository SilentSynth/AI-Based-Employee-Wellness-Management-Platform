import json
import tempfile
import unittest
from pathlib import Path

from app.nlp.taxonomy import TAXONOMIES,SIX_LABELS,SEMEVAL_REPLACEMENTS,artifact_labels,map_labels
from ml.data import read_rows
from ml.select_sixth_emotion import choose_replacement,clean_head_metadata
from ml.training_weights import training_positive_weights


class SixthEmotionTests(unittest.TestCase):
    def test_head_metadata_keeps_parent_training_settings_separate(self):
        parent={'taxonomy':'workplace6','positive_weighting':{'weights':[1]*6},'completed_steps':160}
        metadata={'labels':['optimism'],'taxonomy':'semeval6_optimism','threshold':.5,
                  'positive_weighting':parent['positive_weighting'],'completed_steps':160,
                  'output_heads':{'optimism':{'threshold':.35}}}
        cleaned=clean_head_metadata(metadata,parent)
        self.assertNotIn('positive_weighting',cleaned)
        self.assertNotIn('completed_steps',cleaned)
        self.assertEqual(cleaned['parent_training']['completed_steps'],160)
        self.assertEqual(cleaned['validation_thresholds_folded_into_bias'],[.35])

    def test_negative_only_training_examples_count_towards_weighting_when_declared(self):
        rows=[{'labels':['joy']},{'labels':[]},{'labels':[]},{'labels':[]}]
        with self.assertRaises(ValueError): training_positive_weights(rows,['joy'])
        weighted=training_positive_weights(rows,['joy'],allow_empty_labels=True)
        self.assertEqual(weighted['records'],4)
        self.assertEqual(weighted['support'],[1])
        self.assertAlmostEqual(weighted['weights'][0],3**.5)

    def test_selection_uses_validation_score_and_eligibility(self):
        results={'love':{'eligible':True,'validation_f1':.7,'validation_support':100},
                 'optimism':{'eligible':True,'validation_f1':.8,'validation_support':120},
                 'trust':{'eligible':False,'validation_f1':1.,'validation_support':2}}
        self.assertEqual(choose_replacement(results),'optimism')
        with self.assertRaises(ValueError): choose_replacement({'trust':results['trust']})

    def test_native_taxonomies_do_not_mutate_legacy_neutral_model(self):
        for emotion in SEMEVAL_REPLACEMENTS:
            labels=SIX_LABELS[:-1]+[emotion]
            self.assertEqual(artifact_labels({'taxonomy':'semeval6_'+emotion,'labels':labels}),labels)
        self.assertEqual(TAXONOMIES['workplace6'],SIX_LABELS)
        self.assertEqual(SIX_LABELS[-1],'neutral')
        with self.assertRaises(ValueError): map_labels(['joy'],'semeval6_optimism')

    def test_negative_only_examples_require_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'negative.jsonl'
            path.write_text(json.dumps({'text':'The meeting starts at ten.','labels':[]}),encoding='utf-8')
            with self.assertRaises(ValueError): read_rows(path,SIX_LABELS)
            self.assertEqual(read_rows(path,SIX_LABELS[:-1]+['optimism'],allow_empty_labels=True)[0]['labels'],[])
