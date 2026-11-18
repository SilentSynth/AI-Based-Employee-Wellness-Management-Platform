import numpy as np
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, multilabel_confusion_matrix


def multilabel_metrics(truth, probabilities, labels, threshold=0.5):
    truth, probabilities = np.asarray(truth), np.asarray(probabilities)
    predicted = (probabilities >= threshold).astype(int)
    p, r, f, support = precision_recall_fscore_support(truth, predicted, average=None, zero_division=0)
    macro = precision_recall_fscore_support(truth, predicted, average="macro", zero_division=0)
    weighted = precision_recall_fscore_support(truth, predicted, average="weighted", zero_division=0)
    matrices = multilabel_confusion_matrix(truth, predicted)
    return {"macro_precision": float(macro[0]), "macro_recall": float(macro[1]),
            "macro_f1": float(macro[2]), "subset_accuracy": float(accuracy_score(truth, predicted)),
            "micro_f1": float(precision_recall_fscore_support(truth, predicted, average="micro", zero_division=0)[2]),
            "weighted_precision": float(weighted[0]), "weighted_recall": float(weighted[1]),
            "weighted_f1": float(weighted[2]),
            "brier_score": float(np.mean((probabilities - truth) ** 2)),
            "per_class": {label: {"precision": float(p[i]), "recall": float(r[i]),
                                    "f1": float(f[i]), "support": int(support[i]),
                                    "confusion_matrix_tn_fp_fn_tp": matrices[i].tolist()}
                          for i, label in enumerate(labels)}}
