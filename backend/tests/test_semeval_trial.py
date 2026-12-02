import unittest
import torch
from ml.semeval_cpu_trial import check_parent_separation,select_candidate,describe_transfer
from ml.data import fingerprint


class SemEvalTrialTests(unittest.TestCase):
    def test_new_validation_metrics_do_not_inherit_parent_benchmark_claims(self):
        parent={'data_hashes':{'train':'parent'},'best_validation_metric':.66,'completed_epoch':4}
        protocol={'steps':160,'batch_size':16,'learning_rate':2e-5,'cpu_threads':2}
        selection={'selected':'candidate','candidate_validation':{'macro_f1':.72},'weighting':{'weights':[1]*6},'trainable':{'frozen_transformer_layers':4}}
        result=describe_transfer({'best_validation_metric':.66},parent,protocol,selection,[{'epoch':.4}])
        self.assertEqual(result['best_validation_metric'],.72)
        self.assertEqual(result['parent_best_validation_metric'],.66)
        self.assertEqual(result['gradient_accumulation'],1)
        self.assertEqual(parent['best_validation_metric'],.66)

    def test_transfer_rejects_parent_training_and_selection_overlap(self):
        for key in ['training_text_hashes','selection_text_hashes']:
            parent={'training_text_hashes':[],'selection_text_hashes':[],key:[fingerprint('Already seen text')]}
            with self.assertRaises(ValueError):
                check_parent_separation(parent,{'test':[{'text':'ALREADY seen text','labels':['joy']}]})
        check_parent_separation({'training_text_hashes':[],'selection_text_hashes':[]},
                                {'test':[{'text':'Independent text','labels':['joy']}]})

    def test_candidate_selection_requires_fixed_validation_gain(self):
        self.assertEqual(select_candidate(.70,.704),'baseline')
        self.assertEqual(select_candidate(.70,.706),'candidate')
        self.assertEqual(select_candidate(.70,.69),'baseline')

    def test_bias_threshold_folding_preserves_multilabel_decisions(self):
        layer=torch.nn.Linear(3,6)
        features=torch.randn(40,3)
        thresholds=torch.tensor([.25,.35,.6,.7,.45,.8])
        before=torch.sigmoid(layer(features))>=thresholds
        with torch.no_grad(): layer.bias.sub_(torch.logit(thresholds))
        after=torch.sigmoid(layer(features))>=.5
        self.assertTrue(torch.equal(before,after))
