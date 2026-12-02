"""Real local artifact equivalence across CLI batch sizes; no accuracy claim."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from moodmentor import MoodMentor
from moodmentor.cli import read_texts


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--model',required=True);parser.add_argument('--input',required=True);parser.add_argument('--output',required=True)
    args=parser.parse_args();texts=read_texts(args.input)[:32]
    with MoodMentor('mixed',args.model,batch_size=32) as mentor:
        small=mentor.analyze_many(texts,batch_size=8)
        large=mentor.analyze_many(texts,batch_size=32)
    difference=0.;same_labels=True;same_suggestions=True
    for left,right in zip(small,large):
        a={row['label']:row['confidence'] for row in left['transformer']['scores']};b={row['label']:row['confidence'] for row in right['transformer']['scores']}
        difference=max(difference,max(abs(a[key]-b[key]) for key in a))
        same_labels &= {row['label'] for row in left['transformer']['emotions']}=={row['label'] for row in right['transformer']['emotions']}
        same_suggestions &= [row['catalog_key'] for row in left['recommendations']]==[row['catalog_key'] for row in right['recommendations']]
    digest=hashlib.sha256()
    with (Path(args.model)/'model.safetensors').open('rb') as handle:
        for chunk in iter(lambda:handle.read(8*1024*1024),b''):digest.update(chunk)
    report={'rows':len(texts),'batch_sizes':[8,32],'selected_labels_match':bool(same_labels),'suggestions_match':bool(same_suggestions),
            'max_score_difference':round(difference,8),'tolerance':1e-5,'passed':bool(same_labels and same_suggestions and difference<=1e-5),
            'checkpoint_sha256':digest.hexdigest(),'scope':'Software equivalence on synthetic examples, not accuracy evaluation.'}
    Path(args.output).write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
