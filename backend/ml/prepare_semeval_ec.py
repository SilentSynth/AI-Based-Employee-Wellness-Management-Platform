"""Project official English E-c annotations into five emotions plus true Neutral.

Source: Mohammad et al., SemEval-2018 Task 1, https://aclanthology.org/S18-1001/
Source data must stay local under its original no-redistribution terms.
"""
import argparse
import csv
import io
import json
import zipfile
from pathlib import Path

from app.nlp.preprocessor import preprocessor
from app.nlp.taxonomy import SIX_LABELS
from ml.data import assert_disjoint, file_hash, fingerprint, write_rows

SOURCE_URL='https://saifmohammad.com/WebDocs/AIT-2018/AIT2018-DATA/SemEval2018-Task1-all-data.zip'
SOURCE_LABELS=['anger','anticipation','disgust','fear','joy','love','optimism','pessimism','sadness','surprise','trust']
MEMBERS={split:'SemEval2018-Task1-all-data/English/E-c/2018-E-c-En-'+suffix+'.txt'
         for split,suffix in [('train','train'),('validation','dev'),('test','test-gold')]}


def project(row):
    values={label:row[label].strip() for label in SOURCE_LABELS}
    if any(value not in {'0','1'} for value in values.values()):
        raise ValueError('E-c labels must be binary 0/1; do not substitute a sentiment/intensity subtask')
    present={label for label,value in values.items() if value=='1'}
    labels=[label for label in SIX_LABELS if label in present]
    if not present:
        labels=['neutral']
    # An optimism/love/etc.-only example is outside this projection, not Neutral.
    return {'text':row['Tweet'],'labels':labels} if labels else None


def prepare(archive,output):
    archive,output=Path(archive),Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError('Use a fresh empty output directory')
    splits,counts,seen={}, {},set()
    with zipfile.ZipFile(archive) as source:
        for split in ['test','validation','train']:
            info=source.getinfo(MEMBERS[split])
            if info.file_size > 20*1024*1024:
                raise ValueError('Unexpectedly large E-c source file')
            reader=csv.DictReader(io.StringIO(source.read(info).decode('utf-8-sig')),delimiter='\t')
            if reader.fieldnames != ['ID','Tweet',*SOURCE_LABELS]:
                raise ValueError('Expected official English E-c columns')
            rows=[]
            audit={'original':0,'excluded_other_emotions_only':0,'unreadable':0,'duplicates':0}
            for raw in reader:
                audit['original']+=1
                row=project(raw)
                if row is None:
                    audit['excluded_other_emotions_only']+=1
                    continue
                cleaned=preprocessor.clean_text(row['text'])
                if not cleaned:
                    audit['unreadable']+=1
                    continue
                key=fingerprint(cleaned)
                if key in seen:
                    audit['duplicates']+=1
                    continue
                seen.add(key)
                rows.append(row)
            if not rows:
                raise ValueError(f'No retained examples in {split}')
            splits[split]=rows
            counts[split]={**audit,'retained':len(rows),
                'multi_label':sum(len(row['labels'])>1 for row in rows),
                'support':{label:sum(label in row['labels'] for row in rows) for label in SIX_LABELS}}
    assert_disjoint(splits)
    output.mkdir(parents=True,exist_ok=True)
    for split,rows in splits.items(): write_rows(output/f'{split}.jsonl',rows)
    manifest={'dataset':'semeval2018_ec','language':'English','taxonomy':'workplace6','labels':SIX_LABELS,
        'source_url':SOURCE_URL,'source_archive_sha256':file_hash(archive),'source_members':MEMBERS,
        'citation':'Mohammad et al. (2018), https://aclanthology.org/S18-1001/',
        'source_terms':'Cite the authors; do not redistribute data. Keep generated rows local/ignored.',
        'projection':'Direct joy/sadness/anger/fear/disgust; neutral only when all 11 original flags are zero. Exclude other-emotion-only rows; preserve all retained mixed labels.',
        'split_protocol':'Official membership retained; normalized duplicate priority test > validation > train; no examples moved between splits. Report as a six-label projection, not the unmodified official benchmark.',
        'counts':counts,'data_hashes':{split:file_hash(output/f'{split}.jsonl') for split in splits}}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    print(json.dumps(prepare(args.archive,args.output),indent=2))
