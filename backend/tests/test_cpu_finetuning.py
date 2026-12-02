import unittest
import torch
from transformers import DistilBertConfig,DistilBertForSequenceClassification
from ml.cpu_finetuning import configure_trainable_layers,length_ordered_evaluation


class CpuFinetuningTests(unittest.TestCase):
    def test_length_ordering_preserves_all_examples_and_their_labels(self):
        from datasets import Dataset
        rows=[{'input_ids':[1,2,3],'labels':[1.,0.]},{'input_ids':[4],'labels':[0.,1.]},
              {'input_ids':[5,6],'labels':[1.,1.]}]
        dataset=Dataset.from_list(rows)
        ordered=length_ordered_evaluation(dataset)
        self.assertEqual(list(ordered),[rows[1],rows[2],rows[0]])
        self.assertEqual(list(dataset),rows)
        self.assertEqual(ordered.column_names,dataset.column_names)

    def model(self):
        return DistilBertForSequenceClassification(DistilBertConfig(vocab_size=40,dim=16,hidden_dim=24,
            n_layers=3,n_heads=2,num_labels=6,problem_type='multi_label_classification'))

    def test_only_upper_encoder_and_classifier_update(self):
        model=self.model()
        result=configure_trainable_layers(model,2)
        before={n:p.detach().clone() for n,p in model.named_parameters()}
        optimizer=torch.optim.SGD([p for p in model.parameters() if p.requires_grad],lr=.1)
        model(input_ids=torch.tensor([[1,2,3,4],[4,3,2,1]]),labels=torch.tensor([[1.,0,0,1,0,0],[0.,1,0,0,1,0]])).loss.backward()
        optimizer.step()
        for name,parameter in model.named_parameters():
            if not parameter.requires_grad:
                self.assertTrue(torch.equal(parameter,before[name]),name)
        self.assertTrue(any(not torch.equal(p,before[n]) for n,p in model.distilbert.transformer.layer[-1].named_parameters(prefix='distilbert.transformer.layer.2')))
        self.assertFalse(torch.equal(model.classifier.weight,before['classifier.weight']))
        self.assertLess(result['trainable_parameters'],sum(p.numel() for p in model.parameters()))

    def test_invalid_or_head_only_policies_are_rejected(self):
        for count in [-1,3,True]:
            with self.assertRaises(ValueError): configure_trainable_layers(self.model(),count)
        with self.assertRaises(ValueError): configure_trainable_layers(torch.nn.Linear(2,2),1)
