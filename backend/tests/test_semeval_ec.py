import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from ml.prepare_semeval_ec import project,prepare,SOURCE_LABELS,MEMBERS


def row(text='Example text',labels=()):
    return {'ID':'fixture','Tweet':text,**{label:str(int(label in labels)) for label in SOURCE_LABELS}}


class SemEvalProjectionTests(unittest.TestCase):
    def test_multilabel_examples_are_retained_without_collapsing_to_one_class(self):
        self.assertEqual(project(row(labels=['sadness','fear','love']))['labels'],['sadness','fear'])

    def test_other_emotions_are_never_converted_to_neutral(self):
        for label in ['love','optimism','surprise','trust','anticipation','pessimism']:
            self.assertIsNone(project(row(labels=[label])))
        self.assertEqual(project(row())['labels'],['neutral'])

    def test_nonbinary_flags_are_rejected(self):
        data=row();data['joy']='-1'
        with self.assertRaises(ValueError): project(data)

    def test_official_memberships_and_duplicate_priority(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); archive=root/'source.zip'; output=root/'prepared'
            records={'test':[row('Shared sentence', ['fear']),row('Test neutral')],
                     'validation':[row('Validation sentence',['joy']),row('Outside projection',['love'])],
                     'train':[row('Shared sentence',['joy']),row('Training sentence',['anger','disgust'])]}
            with zipfile.ZipFile(archive,'w') as source:
                for split,rows in records.items():
                    stream=io.StringIO();writer=csv.DictWriter(stream,fieldnames=['ID','Tweet',*SOURCE_LABELS],delimiter='\t')
                    writer.writeheader();writer.writerows(rows);source.writestr(MEMBERS[split],stream.getvalue())
            report=prepare(archive,output)
            self.assertEqual(report['counts']['train']['duplicates'],1)
            self.assertEqual(report['counts']['train']['retained'],1)
            self.assertEqual(report['counts']['train']['multi_label'],1)
            self.assertEqual(report['counts']['validation']['excluded_other_emotions_only'],1)
            self.assertEqual(report['counts']['test']['support']['neutral'],1)
            self.assertIn('Shared sentence',(output/'test.jsonl').read_text())
            self.assertNotIn('Shared sentence',(output/'train.jsonl').read_text())
            with self.assertRaises(ValueError): prepare(archive,output)
