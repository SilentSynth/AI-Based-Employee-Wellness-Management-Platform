import hashlib
import tempfile
import unittest
from pathlib import Path

import torch
from safetensors.torch import save_file
from torch import nn
from transformers import AutoModelForSequenceClassification, DistilBertConfig, DistilBertForSequenceClassification

from app.nlp.residual_head import attach_residual_head, checkpoint_hash, make_adapter
from app.nlp.taxonomy import SIX_LABELS


class ResidualArtifactTests(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(2)
        torch.manual_seed(7)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        config = DistilBertConfig(vocab_size=32, dim=16, hidden_dim=32, n_layers=1, n_heads=2,
                                 num_labels=6, dropout=0., attention_dropout=0.,
                                 problem_type='multi_label_classification',
                                 id2label=dict(enumerate(SIX_LABELS)))
        self.model = DistilBertForSequenceClassification(config).eval()
        self.model.save_pretrained(self.root)
        self.metadata = {'taxonomy': 'workplace6', 'labels': SIX_LABELS, 'threshold': .5}
        self.spec = {'version': 1, 'file': 'residual.safetensors', 'labels': ['anger'],
                     'input_size': 16, 'hidden_size': 4}

    def tearDown(self):
        self.temp.cleanup()

    def save_adapter(self, bias):
        adapters = nn.ModuleDict({'anger': make_adapter(16, 4)})
        with torch.no_grad():
            adapters['anger'][-1].weight.zero_()
            adapters['anger'][-1].bias.fill_(bias)
        save_file(adapters.state_dict(), str(self.root / self.spec['file']))
        return {**self.metadata, 'residual_head': self.spec}

    def test_local_roundtrip_modifies_only_requested_output(self):
        tokens = {'input_ids': torch.tensor([[1, 2, 3, 4]]), 'attention_mask': torch.ones((1, 4), dtype=torch.long)}
        with torch.inference_mode():
            before = self.model(**tokens).logits
        metadata = self.save_adapter(1.)
        restored = AutoModelForSequenceClassification.from_pretrained(self.root, local_files_only=True)
        restored = attach_residual_head(restored, metadata, self.root).eval()
        with torch.inference_mode():
            after = restored(**tokens).logits
        expected = before.clone()
        expected[:, SIX_LABELS.index('anger')] += 1.
        torch.testing.assert_close(after, expected)
        self.assertTrue(torch.equal(before[:, 0], after[:, 0]))

    def test_checkpoint_hash_includes_sidecar_and_preserves_legacy_identity(self):
        expected = hashlib.sha256((self.root / 'model.safetensors').read_bytes()).hexdigest()
        self.assertEqual(checkpoint_hash(self.root, self.metadata), expected)
        metadata = self.save_adapter(1.)
        before = checkpoint_hash(self.root, metadata)
        self.save_adapter(2.)
        self.assertNotEqual(before, checkpoint_hash(self.root, metadata))

    def test_joy_adapter_rejected(self):
        metadata = self.save_adapter(1.)
        metadata['residual_head'] = {**self.spec, 'labels': ['joy']}
        with self.assertRaises(ValueError):
            attach_residual_head(self.model, metadata, self.root)

    def test_legacy_model_needs_no_sidecar(self):
        self.assertIs(attach_residual_head(self.model, self.metadata, self.root), self.model)

    def test_clause_policy_changes_cache_identity_without_changing_weights(self):
        original = checkpoint_hash(self.root, self.metadata)
        metadata = {**self.metadata, 'clause_evidence': {'version':1,'full_text_floor':.2,'clause_threshold':.85,'max_clauses':6}}
        self.assertNotEqual(original,checkpoint_hash(self.root,metadata))
        other = {**metadata, 'clause_evidence': {**metadata['clause_evidence'],'clause_threshold':.9}}
        self.assertNotEqual(checkpoint_hash(self.root,metadata),checkpoint_hash(self.root,other))
        self.assertNotEqual(checkpoint_hash(self.root,metadata),checkpoint_hash(self.root,{**metadata,'threshold':.6}))


if __name__ == '__main__':
    unittest.main()
