"""Choose Neutral's replacement on a common train/validation population only.

All official examples are retained, including no-target-emotion negatives. Test
scores are descriptive: this source test has already been inspected in prior work.
"""
import argparse
import csv
import io
import json
import warnings
import zipfile
from pathlib import Path

import numpy as np
import torch
from scipy.special import expit,logit
from sklearn.linear_model import LogisticRegression
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits
from transformers import AutoTokenizer,AutoModelForSequenceClassification

from app.nlp.preprocessor import preprocessor
from app.nlp.taxonomy import SIX_LABELS,SEMEVAL_REPLACEMENTS,TAXONOMIES
from ml.data import fingerprint,file_hash,write_rows,assert_disjoint
from ml.metrics import multilabel_metrics
from ml.prepare_semeval_ec import SOURCE_LABELS,MEMBERS
from ml.refit_heads import features,select_head


def source_rows(archive):
    splits,counts,seen={}, {},set()
    with zipfile.ZipFile(archive) as source:
        for split in ['test','validation','train']:
            reader=csv.DictReader(io.StringIO(source.read(MEMBERS[split]).decode('utf-8-sig')),delimiter='\t')
            if reader.fieldnames!=['ID','Tweet',*SOURCE_LABELS]: raise ValueError('Expected English E-c columns')
            rows=[];duplicates=0
            for raw in reader:
                if any(raw[label] not in {'0','1'} for label in SOURCE_LABELS): raise ValueError('Expected binary flags')
                cleaned=preprocessor.clean_text(raw['Tweet'])
                if not cleaned: raise ValueError('Unexpected unreadable source example; audit before proceeding')
                key=fingerprint(cleaned)
                if key in seen:
                    duplicates+=1
                    continue
                seen.add(key)
                rows.append({'text':raw['Tweet'],'labels':[label for label in SOURCE_LABELS if raw[label]=='1']})
            splits[split]=rows
            counts[split]={'rows':len(rows),'duplicates_removed':duplicates,
                'all_source_emotions_absent':sum(not row['labels'] for row in rows)}
    assert_disjoint(splits)
    return splits,counts


def choose_replacement(results):
    eligible=[(label,result) for label,result in results.items() if result.get('eligible')]
    if not eligible: raise ValueError('No replacement meets the fixed training/validation eligibility rule')
    return max(eligible,key=lambda pair:(pair[1]['validation_f1'],pair[1]['validation_support'],pair[0]))[0]


def clean_head_metadata(metadata,parent):
    """Do not mislabel inherited encoder training settings as new head fitting."""
    fields=['base_model','base_revision','taxonomy','labels','threshold','max_length','seed','dataset','experiment',
        'selected_replacement','parent_checkpoint_sha256','source_archive_sha256','data_hashes',
        'training_text_hashes','selection_text_hashes','threshold_protocol','no_emotion_policy','benchmark_notice',
        'deployment_changed','best_validation_metric','selection_metric','output_heads']
    result={key:metadata[key] for key in fields if key in metadata}
    result['parent_training']={key:parent.get(key) for key in ['dataset','taxonomy','labels','completed_steps',
        'completed_epoch','best_validation_metric','data_hashes','positive_weighting','validation_thresholds_folded_into_bias']}
    result['head_training']={'encoder_updated':False,'pre_classifier_updated':False,
        'method':'Validation-selected original/regularized logistic linear heads; classifier biases absorb validation thresholds',
        'optimizer_steps_for_encoder':0,'classifier_runtime':'Native DistilBERT linear layer; no sklearn dependency at inference'}
    result['validation_thresholds_folded_into_bias']=[metadata['output_heads'][label]['threshold'] for label in metadata['labels']]
    result.update(torch=torch.__version__,numpy=np.__version__,allow_empty_labels=True)
    return result


def fit_output(label,train_rows,val_rows,x_train,x_val,original=None):
    y_train=np.asarray([int(label in row['labels']) for row in train_rows])
    y_val=np.asarray([int(label in row['labels']) for row in val_rows])
    support=int(y_train.sum()); val_support=int(y_val.sum())
    candidates=[{'name':'original' if original else 'no-positive-control',
                 'probabilities':expit(x_val@original[0]+original[1]) if original else np.zeros(len(y_val)),
                 'weight':original[0] if original else None,'bias':original[1] if original else None}]
    records=[]
    for regularization in [.1,1.]:
        for balanced in [False,True]:
            weights={0:1.,1:min(4.,np.sqrt((len(y_train)-support)/max(1,support)))} if balanced else None
            estimator=LogisticRegression(C=regularization,solver='liblinear',class_weight=weights,max_iter=300,random_state=42)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always',ConvergenceWarning)
                estimator.fit(x_train,y_train)
            converged=not any(issubclass(w.category,ConvergenceWarning) for w in caught)
            name=f'logistic-C{regularization}-'+('sqrt-balanced' if balanced else 'unweighted')
            records.append({'name':name,'converged':converged})
            if converged:
                candidates.append({'name':name,'probabilities':estimator.predict_proba(x_val)[:,1],
                    'weight':estimator.coef_[0].copy(),'bias':float(estimator.intercept_[0])})
    choice=select_head(y_val,candidates,minimum_gain=.005)
    selected=candidates[choice['index']]
    if selected['weight'] is None: raise ValueError(f'No usable fitted output for {label}')
    return {'eligible':True,'training_support':support,'validation_support':val_support,
            'validation_f1':choice['f1'],'method':choice['name'],'threshold':choice['threshold'],'fits':records}, selected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',required=True)
    parser.add_argument('--model',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--threads',type=int,default=2)
    args=parser.parse_args()
    if not 1<=args.threads<=32: parser.error('Threads must be 1–32')
    torch.set_num_threads(args.threads)
    archive,root,out=map(Path,[args.archive,args.model,args.output])
    if (out/'model').exists(): parser.error('Frozen model exists; choose a fresh output to avoid repeating test evaluation')
    out.mkdir(parents=True,exist_ok=True)
    metadata=json.loads((root/'milestone2.json').read_text(encoding='utf-8'))
    if metadata['labels']!=SIX_LABELS or metadata.get('clause_evidence') or metadata.get('residual_head'):
        parser.error('Use the six-label SemEval transfer checkpoint without inference extensions')
    model_hash=file_hash(root/'model.safetensors')
    protocol={'source_archive_sha256':file_hash(archive),'source_checkpoint_sha256':model_hash,
        'fixed_labels':SIX_LABELS[:-1],'candidates':SEMEVAL_REPLACEMENTS,'selection':'Highest sixth-output validation F1 on the same full validation population; ties by validation support then alphabetical name.',
        'minimum_training_positives':100,'minimum_validation_positives':25,
        'head_grid':{'C':[.1,1.],'weighting':['none','sqrt positive capped at 4'],'thresholds':'0.1–0.9 step .025; ties closest to .5; minimum gain .005 for changing a control head'},
        'population':'Retain no-selected-emotion rows as all-negative targets. No candidate-dependent filtering.',
        'test_notice':'Previously inspected SemEval source test; descriptive new-task comparison, not a new blind benchmark.',
        'annotation_notice':'Same human-annotated E-c source for all candidates; aggregate gold flags do not supply individual-annotator agreement per example.'}
    protocol_file=out/'protocol.json'
    if protocol_file.exists() and json.loads(protocol_file.read_text())!=protocol: raise ValueError('Resume protocol/source mismatch')
    protocol_file.write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    splits,counts=source_rows(archive)
    blocked=set(metadata['training_text_hashes'])
    for split in ['validation','test']:
        if blocked & {fingerprint(row['text']) for row in splits[split]}: raise ValueError('Source encoder trained on evaluation texts')
    tokenizer=AutoTokenizer.from_pretrained(root,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(root,local_files_only=True).eval()
    arrays={split:features(model,tokenizer,splits[split],metadata,out,split,model_hash,32) for split in ['train','validation']}
    original_w=model.classifier.weight.detach().numpy().copy();original_b=model.classifier.bias.detach().numpy().copy()
    results,heads={},{}
    with threadpool_limits(limits=args.threads):
        for index,label in enumerate(SIX_LABELS[:-1]):
            results[label],heads[label]=fit_output(label,splits['train'],splits['validation'],arrays['train'],arrays['validation'],(original_w[index],original_b[index]))
            print('Fixed label',label,'validation F1',results[label]['validation_f1'],flush=True)
        for label in SEMEVAL_REPLACEMENTS:
            support=sum(label in row['labels'] for row in splits['train']); validation_support=sum(label in row['labels'] for row in splits['validation'])
            if support<100 or validation_support<25:
                results[label]={'eligible':False,'training_support':support,'validation_support':validation_support}
                continue
            results[label],heads[label]=fit_output(label,splits['train'],splits['validation'],arrays['train'],arrays['validation'])
            print('Replacement',label,'validation F1',results[label]['validation_f1'],flush=True)
    replacement=choose_replacement({label:results[label] for label in SEMEVAL_REPLACEMENTS})
    labels=SIX_LABELS[:-1]+[replacement];taxonomy='semeval6_'+replacement
    if TAXONOMIES[taxonomy]!=labels: raise ValueError('New taxonomy order mismatch')
    selected={'replacement':replacement,'labels':labels,'results':results,'counts':counts,
              'test_used_for_selection':False,'protocol':protocol}
    (out/'validation_selection.json').write_text(json.dumps(selected,indent=2),encoding='utf-8')
    print('Frozen replacement:',replacement,flush=True)
    # Export the selected linear heads into the existing DistilBERT; no extra classifier runtime.
    w=np.stack([heads[label]['weight'] for label in labels]).astype(np.float32)
    b=np.asarray([heads[label]['bias']-logit(results[label]['threshold']) for label in labels],dtype=np.float32)
    validation_probabilities=expit(arrays['validation']@w.T+b)
    expected=np.column_stack([heads[label]['probabilities']>=results[label]['threshold'] for label in labels])
    if not np.array_equal(validation_probabilities>=.5,expected): raise ValueError('Export changed validation decisions')
    selected['frozen_validation']=multilabel_metrics(
        [[int(label in row['labels']) for label in labels] for row in splits['validation']],validation_probabilities,labels,.5)
    (out/'validation_selection.json').write_text(json.dumps(selected,indent=2),encoding='utf-8')
    with torch.no_grad():
        model.classifier.weight.copy_(torch.from_numpy(w));model.classifier.bias.copy_(torch.from_numpy(b))
    model.config.id2label=dict(enumerate(labels));model.config.label2id={label:i for i,label in enumerate(labels)}
    frozen=out/'model';model.save_pretrained(frozen);tokenizer.save_pretrained(frozen)
    data=out/'data';data.mkdir(exist_ok=True)
    projected={split:[{'text':row['text'],'labels':[label for label in labels if label in row['labels']]} for row in rows] for split,rows in splits.items()}
    for split,rows in projected.items(): write_rows(data/f'{split}.jsonl',rows)
    new_metadata={**metadata,'taxonomy':taxonomy,'labels':labels,'threshold':.5,
        'dataset':'semeval2018_ec_native6','experiment':'validation-selected-sixth-label-v1','selected_replacement':replacement,
        'parent_checkpoint_sha256':model_hash,'data_hashes':{split:file_hash(data/f'{split}.jsonl') for split in splits},
        'training_text_hashes':sorted(blocked | {fingerprint(row['text']) for row in splits['train']}),
        'selection_text_hashes':sorted(set(metadata['selection_text_hashes']) | {fingerprint(row['text']) for row in splits['validation']}),
        'threshold_protocol':'Validation-selected per-label thresholds folded into biases. Label selected by validation, test not used.',
        'no_emotion_policy':'All-negative targets are valid. No selected label means no clear supported emotion, not an inferred Neutral label.',
        'benchmark_notice':protocol['test_notice'],'deployment_changed':False}
    new_metadata.update(parent_best_validation_metric=metadata.get('best_validation_metric'),
        best_validation_metric=selected['frozen_validation']['macro_f1'],
        selection_metric='Validation macro F1 after output-head and sixth-label selection on full official validation population',
        output_heads={label:{key:results[label][key] for key in ['method','threshold','training_support','validation_support']} for label in labels})
    new_metadata=clean_head_metadata(new_metadata,metadata)
    (frozen/'milestone2.json').write_text(json.dumps(new_metadata,indent=2),encoding='utf-8')
    (data/'manifest.json').write_text(json.dumps({'dataset':'semeval2018_ec_native6','taxonomy':taxonomy,'labels':labels,
        'counts':counts,'allow_empty_labels':True,'protocol':protocol,'data_hashes':new_metadata['data_hashes']},indent=2),encoding='utf-8')
    # Only the chosen sixth label is evaluated; other candidate test outcomes are never ranked.
    test_features=features(model,tokenizer,splits['test'],metadata,out,'test',model_hash,32)
    probabilities=expit(test_features@w.T+b)
    targets=np.asarray([[int(label in row['labels']) for label in labels] for row in splits['test']])
    test=multilabel_metrics(targets,probabilities,labels,.5)
    test.update(dataset='semeval2018_ec_native6',labels=labels,samples=len(targets),target=.85,target_met=test['macro_f1']>=.85,
        selected_replacement=replacement,checkpoint_sha256=file_hash(frozen/'model.safetensors'),
        data_hashes=new_metadata['data_hashes'],protocol=protocol['test_notice'],deployment_changed=False,
        no_selected_emotion_rows=int((targets.sum(axis=1)==0).sum()))
    (out/'test_metrics.json').write_text(json.dumps(test,indent=2),encoding='utf-8')
    np.savez_compressed(out/'selected_test_predictions.npz',truth=targets,probabilities=probabilities,labels=np.asarray(labels))
    print(json.dumps(test,indent=2),flush=True)


if __name__=='__main__':
    main()
