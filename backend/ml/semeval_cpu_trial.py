"""Bounded cross-dataset CPU trial; native six-label SemEval E-c projection.

Select model and thresholds using validation only, then run the frozen test once.
Never modifies application configuration or the source checkpoint.
"""
import argparse
import copy
import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from datasets import Dataset
from transformers import AutoModelForSequenceClassification,AutoTokenizer,DataCollatorWithPadding,TrainingArguments,set_seed

from app.nlp.preprocessor import preprocessor
from app.nlp.taxonomy import SIX_LABELS,artifact_labels
from ml.data import read_rows,assert_disjoint,file_hash,fingerprint
from ml.metrics import multilabel_metrics
from ml.thresholds import fit_thresholds
from ml.train_improved import BalancedTrainer
from ml.training_weights import training_positive_weights
from ml.cpu_finetuning import configure_trainable_layers


def select_candidate(baseline,candidate,minimum_gain=.005):
    return 'candidate' if candidate >= baseline+minimum_gain else 'baseline'


def check_parent_separation(parent,splits):
    exposed=set(parent['training_text_hashes']) | set(parent['selection_text_hashes'])
    for split,rows in splits.items():
        if exposed & {fingerprint(row['text']) for row in rows}:
            raise ValueError(f'{split} overlaps the parent model training/selection texts; stop transfer trial')


def describe_transfer(metadata,parent,protocol,selection,training_log):
    """Keep source-training metrics distinct from the new benchmark's metrics."""
    result=copy.deepcopy(metadata)
    continued=selection['selected']=='candidate'
    completed=training_log[-1].get('epoch',0) if continued else 0
    result.update(parent_data_hashes=parent['data_hashes'],parent_completed_epoch=parent.get('completed_epoch'),
        parent_best_validation_metric=parent.get('best_validation_metric'),
        best_validation_metric=selection[selection['selected']+'_validation']['macro_f1'],
        selection_metric='SemEval E-c six-label validation macro F1 after validation-only per-emotion threshold tuning',
        completed_epoch=completed,epochs=completed,batch_size=protocol['batch_size'],
        learning_rate=protocol['learning_rate'] if continued else parent.get('learning_rate'),
        positive_weighting=selection['weighting'] if continued else parent.get('positive_weighting'),
        trainable=selection['trainable'] if continued else {'continued_on_new_dataset':False},
        gradient_accumulation=1 if continued else parent.get('gradient_accumulation'),
        effective_batch_size=protocol['batch_size'] if continued else parent.get('effective_batch_size'),
        early_stopping_patience=None if continued else parent.get('early_stopping_patience'),
        mixed_precision='no' if continued else parent.get('mixed_precision'),
        max_steps=protocol['steps'] if continued else 0,
        cpu_threads=protocol['cpu_threads'],
        training_source='GoEmotions parent plus bounded SemEval training' if continued else 'GoEmotions parent; no SemEval weight updates selected',
        threshold_protocol='Per-emotion thresholds selected on SemEval validation and folded into classifier bias; frozen before test.',
        python=platform.python_version(),torch=torch.__version__)
    return result


def truth(rows):
    return np.asarray([[int(label in row['labels']) for label in SIX_LABELS] for row in rows])


def predict(model,tokenizer,rows,max_length,batch_size=32):
    encoded=tokenizer([preprocessor.clean_text(row['text']) for row in rows],truncation=True,max_length=max_length,padding=False)
    order=sorted(range(len(rows)),key=lambda i:len(encoded['input_ids'][i]))
    result=np.zeros((len(rows),len(SIX_LABELS)),dtype=np.float32)
    model.eval()
    started=perf_counter()
    for start in range(0,len(order),batch_size):
        indices=order[start:start+batch_size]
        tokens=tokenizer.pad([{key:values[i] for key,values in encoded.items()} for i in indices],padding=True,return_tensors='pt')
        with torch.inference_mode():
            result[indices]=torch.sigmoid(model(**tokens).logits).cpu().numpy()
        if start%(batch_size*20)==0 or start+batch_size>=len(order):
            print(f'Inference {min(start+batch_size,len(order))}/{len(order)}; {(perf_counter()-started)/60:.1f} minutes',flush=True)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',required=True)
    parser.add_argument('--data',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--steps',type=int,default=160)
    parser.add_argument('--threads',type=int,default=2)
    args=parser.parse_args()
    if args.steps<1 or not 1<=args.threads<=32: parser.error('Positive step count and 1–32 threads required')
    torch.set_num_threads(args.threads);set_seed(42)
    source,data,out=map(Path,[args.model,args.data,args.output])
    if out.exists() and any(out.iterdir()): parser.error('Use a fresh output directory')
    parent=json.loads((source/'milestone2.json').read_text(encoding='utf-8'))
    if artifact_labels(parent)!=SIX_LABELS or parent.get('clause_evidence') or parent.get('residual_head'):
        parser.error('Use the original six-label DistilBERT checkpoint without inference extensions')
    manifest=json.loads((data/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('dataset')!='semeval2018_ec': parser.error('Expected prepared SemEval E-c projection')
    splits={split:read_rows(data/f'{split}.jsonl',SIX_LABELS) for split in ['train','validation','test']}
    assert_disjoint(splits);check_parent_separation(parent,splits)
    for split in splits:
        if file_hash(data/f'{split}.jsonl')!=manifest['data_hashes'][split]: raise ValueError('Prepared split hash mismatch')
    out.mkdir(parents=True,exist_ok=True)
    protocol={'dataset':'semeval2018_ec','labels':SIX_LABELS,'steps':args.steps,'seed':42,'cpu_threads':args.threads,
        'frozen_lower_layers':4,'learning_rate':2e-5,'batch_size':16,'positive_weight_cap':4,
        'minimum_validation_gain':.005,'threshold_selection':'Validation only: per-emotion grid 0.05–0.95 step .025; support below 5 keeps 0.5.',
        'model_selection':'Candidate requires validation-tuned macro F1 gain >=.005; otherwise parent control. No test-driven selection.',
        'parent_checkpoint_sha256':file_hash(source/'model.safetensors'),'data_hashes':manifest['data_hashes'],
        'test_protocol':'One frozen selected model/policy; full projected official test. Separate benchmark from GoEmotions.',
        'source_terms':manifest['source_terms']}
    (out/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    tokenizer=AutoTokenizer.from_pretrained(source,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(source,local_files_only=True)
    if model.config.model_type!='distilbert': parser.error('DistilBERT is required')
    print('Evaluating transferred parent on validation only',flush=True)
    baseline_probs=predict(model,tokenizer,splits['validation'],parent['max_length'])
    targets=truth(splits['validation'])
    baseline_thresholds=fit_thresholds(targets,baseline_probs)
    baseline=multilabel_metrics(targets,baseline_probs,SIX_LABELS,baseline_thresholds['per_label'])
    def encode(batch):
        values=tokenizer([preprocessor.clean_text(text) for text in batch['text']],truncation=True,max_length=parent['max_length'],padding=False)
        values['labels']=[[float(label in names) for label in SIX_LABELS] for names in batch['labels']]
        return values
    datasets={split:Dataset.from_list(splits[split]).map(encode,batched=True,remove_columns=['text']) for split in ['train','validation']}
    order=sorted(range(len(targets)),key=lambda i:len(datasets['validation'][i]['input_ids']))
    datasets['validation']=datasets['validation'].select(order)
    inverse=np.argsort(order)
    validation={}
    def metrics(prediction):
        np.testing.assert_array_equal(prediction.label_ids[inverse],targets)
        probabilities=torch.sigmoid(torch.as_tensor(prediction.predictions)).numpy()[inverse]
        validation['probabilities']=probabilities
        result=multilabel_metrics(targets,probabilities,SIX_LABELS)
        return {key:value for key,value in result.items() if key!='per_class'}
    trainable=configure_trainable_layers(model,4)
    weighting=training_positive_weights(splits['train'],SIX_LABELS,cap=4,power=.5)
    trainer=BalancedTrainer(model=model,processing_class=tokenizer,positive_weights=weighting['weights'],
        data_collator=DataCollatorWithPadding(tokenizer),compute_metrics=metrics,
        args=TrainingArguments(output_dir=str(out/'checkpoints'),max_steps=args.steps,
            per_device_train_batch_size=16,per_device_eval_batch_size=32,learning_rate=2e-5,weight_decay=.01,warmup_ratio=.1,
            eval_strategy='epoch',save_strategy='epoch',save_total_limit=1,load_best_model_at_end=True,metric_for_best_model='macro_f1',
            logging_steps=20,seed=42,data_seed=42,use_cpu=True,dataloader_pin_memory=False,report_to='none'),
        train_dataset=datasets['train'],eval_dataset=datasets['validation'])
    started=perf_counter();trainer.train()
    candidate_probs=validation['probabilities']
    thresholds=fit_thresholds(targets,candidate_probs)
    candidate=multilabel_metrics(targets,candidate_probs,SIX_LABELS,thresholds['per_label'])
    selected=select_candidate(baseline['macro_f1'],candidate['macro_f1'])
    if selected=='baseline':
        model=AutoModelForSequenceClassification.from_pretrained(source,local_files_only=True)
        thresholds=baseline_thresholds
    else:
        model=trainer.model
    selection={'baseline_validation':baseline,'candidate_validation':candidate,'selected':selected,
        'selected_thresholds':thresholds,'trainable':trainable,'weighting':weighting,'training_and_validation_seconds':perf_counter()-started}
    (out/'validation_selection.json').write_text(json.dumps(selection,indent=2),encoding='utf-8')
    (out/'training_log.json').write_text(json.dumps(trainer.state.log_history,indent=2),encoding='utf-8')
    # Fold validation thresholds into linear biases, keeping native .5 deployment.
    with torch.no_grad(): model.classifier.bias.sub_(torch.logit(torch.tensor(thresholds['per_label'],dtype=model.classifier.bias.dtype)))
    model.eval();frozen=out/'model';model.save_pretrained(frozen);tokenizer.save_pretrained(frozen)
    metadata=copy.deepcopy(parent)
    metadata.update(dataset='semeval2018_ec',experiment='semeval-ec-cpu-transfer-v1',threshold=.5,
        parent_checkpoint_sha256=protocol['parent_checkpoint_sha256'],data_hashes=manifest['data_hashes'],
        source_archive_sha256=manifest['source_archive_sha256'],
        training_text_hashes=sorted(set(parent['training_text_hashes']) | ({fingerprint(row['text']) for row in splits['train']} if selected=='candidate' else set())),
        selection_text_hashes=sorted(set(parent['selection_text_hashes']) | {fingerprint(row['text']) for row in splits['validation']}),
        validation_thresholds_folded_into_bias=thresholds['per_label'],selected_source=selected,
        completed_steps=args.steps if selected=='candidate' else 0,trainable=trainable,
        benchmark_notice='Native six-label SemEval E-c projection; not comparable to GoEmotions macro F1; full dataset is not redistributed.')
    metadata=describe_transfer(metadata,parent,protocol,selection,trainer.state.log_history)
    (frozen/'milestone2.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8')
    selected_probs=candidate_probs if selected=='candidate' else baseline_probs
    shifted=torch.sigmoid(torch.logit(torch.tensor(selected_probs).clamp(1e-7,1-1e-7))-
                          torch.logit(torch.tensor(thresholds['per_label']))).numpy()
    expected=selected_probs>=np.asarray(thresholds['per_label'])
    if not np.array_equal(shifted>=.5,expected): raise ValueError('Threshold folding changed validation decisions')
    # Persist the selection and checkpoint BEFORE test inference; no further search.
    print('Frozen validation choice:',selected,'; running test once',flush=True)
    test_probs=predict(model,tokenizer,splits['test'],parent['max_length'])
    result=multilabel_metrics(truth(splits['test']),test_probs,SIX_LABELS,.5)
    result.update(dataset='semeval2018_ec',split='test',samples=len(splits['test']),target=.85,
        target_met=result['macro_f1']>=.85,selected_source=selected,threshold=.5,
        checkpoint_sha256=file_hash(frozen/'model.safetensors'),data_hashes=manifest['data_hashes'],
        protocol=protocol['test_protocol'],python=platform.python_version(),torch=torch.__version__,deployment_changed=False)
    (out/'test_metrics.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    np.savez_compressed(out/'frozen_test_predictions.npz',probabilities=test_probs,truth=truth(splits['test']),labels=np.asarray(SIX_LABELS))
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':
    main()
