"""Tiny offline model checks the real warm-start training path, not accuracy."""
import json
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from transformers import DistilBertConfig, DistilBertForSequenceClassification, DistilBertTokenizerFast

from app.nlp.taxonomy import SIX_LABELS
from ml.data import write_rows, file_hash
from ml.train_improved import main


class EncoderContinuationTests(unittest.TestCase):
    def test_offline_continuation_updates_encoder_and_records_parent(self):
        torch.set_num_threads(2)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); parent=root/'parent'; data=root/'data'; out=root/'trained'
            parent.mkdir(); data.mkdir()
            vocab=parent/'vocab.txt'
            vocab.write_text('[PAD]\n[UNK]\n[CLS]\n[SEP]\n[MASK]\nhappy\nsad\n',encoding='utf-8')
            DistilBertTokenizerFast(vocab_file=str(vocab)).save_pretrained(parent)
            config=DistilBertConfig(vocab_size=7,dim=16,hidden_dim=32,n_layers=1,n_heads=2,
                                   max_position_embeddings=32,num_labels=6,problem_type='multi_label_classification',
                                   id2label=dict(enumerate(SIX_LABELS)),label2id={l:i for i,l in enumerate(SIX_LABELS)})
            model=DistilBertForSequenceClassification(config)
            before=model.distilbert.transformer.layer[0].ffn.lin1.weight.detach().clone()
            model.save_pretrained(parent)
            for split in ['train','validation','test']:
                write_rows(data/f'{split}.jsonl',[{'text':split+' happy one','labels':['joy']},
                                                {'text':split+' sad two','labels':['sadness']}])
            (data/'manifest.json').write_text(json.dumps({'taxonomy':'workplace6'}))
            metadata={'base_model':'distilbert/distilbert-base-uncased','base_revision':'offline-fixture',
                      'taxonomy':'workplace6','labels':SIX_LABELS,
                      'data_hashes':{s:file_hash(data/f'{s}.jsonl') for s in ['train','validation','test']}}
            (parent/'milestone2.json').write_text(json.dumps(metadata))
            argv=['train','--architecture','distilbert','--taxonomy','workplace6','--init-model',str(parent),
                  '--data',str(data),'--output',str(out),'--epochs','1','--batch-size','2',
                  '--gradient-accumulation','1','--max-length','16','--learning-rate','.0001','--warmup-ratio','0']
            with patch.object(sys,'argv',argv): main()
            result=json.loads((out/'milestone2.json').read_text())
            self.assertEqual(result['parent_checkpoint_sha256'],file_hash(parent/'model.safetensors'))
            self.assertEqual(result['labels'],SIX_LABELS)
            self.assertEqual(result['data_hashes'],metadata['data_hashes'])
            restored=DistilBertForSequenceClassification.from_pretrained(out,local_files_only=True)
            self.assertFalse(torch.equal(before,restored.distilbert.transformer.layer[0].ffn.lin1.weight))


if __name__=='__main__': unittest.main()
