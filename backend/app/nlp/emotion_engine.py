"""Local, opt-in transformer inference. Never substitutes heuristics for a model."""
import json
import os
import threading
from pathlib import Path
from time import perf_counter

from app.nlp.taxonomy import ORIGINAL_LABELS as LABELS, artifact_labels
from app.nlp.inference_queue import InferenceQueue, InferenceBusy



class ModelUnavailable(RuntimeError):
    pass


class EmotionEngine:
    def __init__(self, model_path=None, batch_size=8):
        if not 1 <= batch_size <= 32:
            raise ValueError('batch_size must be between 1 and 32')
        self._model_path = model_path
        self._lock = threading.Lock()
        self.model = None
        self.tokenizer = None
        self.metadata = None
        self._inference = InferenceQueue(self._predict_batch, batch_size=batch_size)

    def _load(self):
        with self._lock:
            if self.model is not None:
                return
            from app.core.config import settings
            model_path = str(self._model_path or os.getenv("EMOTION_MODEL_PATH", settings.EMOTION_MODEL_PATH)).strip()
            if not model_path:
                raise ModelUnavailable("No emotion model configured. Train a model, set EMOTION_MODEL_PATH, then retry.")
            try:
                import torch
                # Small CPU batches benefit from a small math team; concurrent OpenMP
                # teams otherwise oversubscribe the CPU. Applies to direct uvicorn too.
                threads = int(os.getenv('EMOTION_CPU_THREADS', '2'))
                if not 1 <= threads <= 32:
                    raise ValueError('EMOTION_CPU_THREADS must be between 1 and 32')
                torch.set_num_threads(threads)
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
        start = perf_counter()
        self._load()
        result = self._inference.submit(text).result()
        # Includes batch collection and queueing, not just the forward pass.
        result['inference_ms'] = round((perf_counter() - start) * 1000, 2)
        return result

    def close(self):
        self._inference.close()

    def predict_many(self, texts):
        """Use the same bounded inference worker for a small ordered local batch."""
        if not 1 <= len(texts) <= 32:
            raise ValueError('Use between one and 32 texts per inference batch')
        start = perf_counter()
        self._load()
        futures = [self._inference.submit(text) for text in texts]
        results = [future.result() for future in futures]
        elapsed = round((perf_counter() - start) * 1000, 2)
        for result in results:
            result['inference_ms'] = elapsed
        return results

    def _predict_batch(self, texts):
        import torch
        if self.metadata.get('clause_evidence'):
            from app.nlp.clause_evidence import contextual_probabilities
            values, supporting = contextual_probabilities(self.model, self.tokenizer, texts, self.metadata)
        else:
            tokens = self.tokenizer(texts, return_tensors="pt", padding=True, truncation=True,
                                    max_length=self.metadata.get("max_length", 128))
            with torch.inference_mode():
                values = torch.sigmoid(self.model(**tokens).logits).cpu().numpy()
            supporting = [{} for _ in texts]
        return [self._format_prediction(probabilities, evidence)
                for probabilities, evidence in zip(values, supporting)]

    def _format_prediction(self, probabilities, evidence):
        threshold = float(self.metadata["threshold"])
        scores = sorted([{"label": label, "confidence": round(float(score), 6),
                          "selected": bool(score >= threshold),
                          **({'evidence': evidence[label]} if label in evidence else {})}
                         for label, score in zip(artifact_labels(self.metadata), probabilities)],
                        key=lambda row: row["confidence"], reverse=True)
        return {"model": self.metadata["base_model"], "taxonomy": self.metadata.get("taxonomy", "goemotions28"), "labels": artifact_labels(self.metadata), "threshold": threshold,
                "scores": scores, "emotions": [s for s in scores if s["selected"]],
                "inference_strategy": "full_text_with_clause_evidence" if self.metadata.get('clause_evidence') else "full_text",
                "uncertain": not any(s["selected"] for s in scores),
                "notice": "Scores are uncalibrated model outputs, not certainty or a diagnosis. Input may be truncated."}


emotion_engine = EmotionEngine()
