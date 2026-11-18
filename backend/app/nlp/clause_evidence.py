"""Bounded, model-based clause evidence. Never labels text using emotion keywords."""
import re

import numpy as np


def split_clauses(text, maximum=6):
    # Do not split 'or': it commonly carries the scope of a negation.
    # Require punctuation or a coordinating contrast, retaining each clause verbatim.
    parts = re.split(r'(?<=[.!?;])\s+|\s*[,;]\s*|\s+\b(?:but|although|while|yet)\b\s+|\s+\band\b\s+', text, flags=re.I)
    result = []
    original = text.strip()
    for part in parts:
        part = re.sub(r'^(?:and|but|although|while|yet)\s+', '', part.strip(), flags=re.I)
        if len(re.findall(r"\b[\w’']+\b", part)) >= 4 and part != original and part not in result:
            result.append(part)
    return result[:maximum] if len(result) > 1 else []


def validate_policy(policy):
    if (policy.get('version') != 1 or not 0 < policy['full_text_floor'] < 1
            or not .5 < policy['clause_threshold'] < 1
            or not 2 <= policy.get('max_clauses', 6) <= 8):
        raise ValueError('Invalid clause-evidence policy')


def fuse_scores(full, clause, labels, threshold, policy):
    validate_policy(policy)
    full, clause = np.asarray(full), np.asarray(clause)
    mask = ((full < threshold) & (full >= policy['full_text_floor'])
            & (clause >= policy['clause_threshold']))
    for i, label in enumerate(labels):
        if label == 'neutral':
            mask[..., i] = False
    return np.where(mask, clause, full), mask


def model_probabilities(model, tokenizer, texts, max_length, batch_size=32):
    import torch
    result = []
    device = next(model.parameters()).device
    for start in range(0, len(texts), batch_size):
        tokens = tokenizer(texts[start:start + batch_size], padding=True, truncation=True,
                           max_length=max_length, return_tensors='pt').to(device)
        with torch.inference_mode():
            result.extend(torch.sigmoid(model(**tokens).logits).cpu().tolist())
    return np.asarray(result)


def contextual_probabilities(model, tokenizer, texts, metadata):
    """Shared app/evaluator inference: original full text plus gated clause evidence."""
    from app.nlp.taxonomy import artifact_labels
    full = model_probabilities(model, tokenizer, texts, metadata.get('max_length', 128))
    policy = metadata.get('clause_evidence')
    evidence = [{} for _ in texts]
    if not policy:
        return full, evidence
    validate_policy(policy)
    clauses, owners = [], []
    for i, text in enumerate(texts):
        parts = split_clauses(text, policy.get('max_clauses', 6))
        clauses.extend(parts); owners.extend([i] * len(parts))
    maximum = np.zeros_like(full)
    supporting_text = [[None] * full.shape[1] for _ in texts]
    if clauses:
        probabilities = model_probabilities(model, tokenizer, clauses, metadata.get('max_length', 128))
        for owner, clause, values in zip(owners, clauses, probabilities):
            for j, value in enumerate(values):
                if value > maximum[owner, j]:
                    maximum[owner, j] = value
                    supporting_text[owner][j] = clause
    labels = artifact_labels(metadata)
    fused, mask = fuse_scores(full, maximum, labels, float(metadata['threshold']), policy)
    for i, j in np.argwhere(mask):
        evidence[i][labels[j]] = {'text': supporting_text[i][j], 'full_text_score': float(full[i, j]),
                                  'clause_score': float(maximum[i, j])}
    return fused, evidence
