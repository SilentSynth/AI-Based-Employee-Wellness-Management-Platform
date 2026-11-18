"""Local, opt-in transformer inference. Never substitutes heuristics for a model."""
import json
import os
import threading
from pathlib import Path
from time import perf_counter

from app.nlp.taxonomy import ORIGINAL_LABELS as LABELS, artifact_labels



class ModelUnavailable(RuntimeError):
    pass


class EmotionEngine:
    def __init__(self):
        self._lock = threading.Lock()
        self.model = None
        self.tokenizer = None
        self.metadata = None

    def _load(self):
        with self._lock:
            if self.model is not None:
                return
            from app.core.config import settings
            model_path = os.getenv("EMOTION_MODEL_PATH", settings.EMOTION_MODEL_PATH).strip()
            if not model_path:
                raise ModelUnavailable("No emotion model configured. Train a model, set EMOTION_MODEL_PATH, then retry.")
            try:
                from transformers import AutoTokenizer, AutoModelForSequenceClassification
                path = Path(model_path)
                metadata = json.loads((path / "milestone2.json").read_text(encoding="utf-8"))
                model = AutoModelForSequenceClassification.from_pretrained(path, local_files_only=True)
                from app.nlp.residual_head import attach_residual_head
                model = attach_residual_head(model, metadata, path)
                labels = [model.config.id2label[i] for i in range(model.config.num_labels)]
                if labels != artifact_labels(metadata) or model.config.problem_type != "multi_label_classification":
                    raise ValueError("Model configuration differs from the declared MoodMentor taxonomy")
                threshold = float(metadata["threshold"])
                if not 0 < threshold < 1:
                    raise ValueError("Invalid threshold")
                tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
                model.eval()
                self.tokenizer, self.metadata, self.model = tokenizer, metadata, model
            except Exception as exc:
                raise ModelUnavailable("Emotion model could not be loaded. Check ML dependencies and the local training artifact, then retry.") from exc

    def predict(self, text):
        self._load()
        import torch
        start = perf_counter()
        evidence = {}
        if self.metadata.get('clause_evidence'):
            from app.nlp.clause_evidence import contextual_probabilities
            values, supporting = contextual_probabilities(self.model, self.tokenizer, [text], self.metadata)
            probabilities, evidence = values[0].tolist(), supporting[0]
        else:
            tokens = self.tokenizer(text, return_tensors="pt", truncation=True,
                                    max_length=self.metadata.get("max_length", 128))
            with torch.inference_mode():
                probabilities = torch.sigmoid(self.model(**tokens).logits)[0].tolist()
        threshold = float(self.metadata["threshold"])
        scores = sorted([{"label": label, "confidence": round(float(score), 6),
                          "selected": score >= threshold,
                          **({'evidence': evidence[label]} if label in evidence else {})}
                         for label, score in zip(artifact_labels(self.metadata), probabilities)],
                        key=lambda row: row["confidence"], reverse=True)
        return {"model": self.metadata["base_model"], "taxonomy": self.metadata.get("taxonomy", "goemotions28"), "labels": artifact_labels(self.metadata), "threshold": threshold,
                "scores": scores, "emotions": [s for s in scores if s["selected"]],
                "inference_strategy": "full_text_with_clause_evidence" if self.metadata.get('clause_evidence') else "full_text",
                "inference_ms": round((perf_counter() - start) * 1000, 2),
                "uncertain": not any(s["selected"] for s in scores),
                "notice": "Scores are uncalibrated model outputs, not certainty or a diagnosis. Input may be truncated."}


emotion_engine = EmotionEngine()
