from pathlib import Path


class MoodMentor:
    """Local input-to-suggestions pipeline. No database writes or external inference."""
    def __init__(self, mode='vader', model_path=None, batch_size=8):
        if mode not in {'vader', 'mixed'}:
            raise ValueError('mode must be vader or mixed')
        if not 1 <= batch_size <= 32:
            raise ValueError('batch_size must be between 1 and 32')
        self.batch_size = batch_size
        from app.nlp.preprocessor import preprocessor
        from app.nlp.vader_engine import vader_engine
        from app.services.recommendations import build_suggestions
        self.mode, self.preprocessor, self.vader = mode, preprocessor, vader_engine
        self.build_suggestions = build_suggestions
        self.engine = None
        if mode == 'mixed':
            from app.nlp.emotion_engine import EmotionEngine
            self.engine = EmotionEngine(Path(model_path).expanduser().resolve() if model_path else None, batch_size=batch_size)

    def _clean(self, text):
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Each entry must contain nonempty text')
        if len(text) > 10000:
            raise ValueError('Each entry must be at most 10,000 characters')
        cleaned = self.preprocessor.clean_text(text)
        if not cleaned:
            raise ValueError('Each entry must contain readable text')
        return cleaned

    def analyze_many(self, texts, batch_size=None):
        batch_size = self.batch_size if batch_size is None else batch_size
        if not 1 <= batch_size <= 32:
            raise ValueError('batch_size must be between 1 and 32')
        results = []
        texts = list(texts)
        for start in range(0, len(texts), batch_size):
            raw = texts[start:start + batch_size]
            cleaned = [self._clean(text) for text in raw]
            emotions = self.engine.predict_many(cleaned) if self.engine else [None] * len(cleaned)
            for text, cleaned_text, transformer in zip(raw, cleaned, emotions):
                scores, polarity, summary = self.vader.analyze(cleaned_text)
                result = {'text':text, 'mode':self.mode, 'baseline':{'scores':scores, 'polarity':polarity, 'summary':summary},
                          'transformer':transformer, 'saved':False}
                result['recommendations'], result['safety'] = self.build_suggestions(result, cleaned_text)
                result['notice'] = 'Language analysis, not a diagnosis. Suggestions are optional and curated.'
                results.append(result)
        return results

    def analyze(self, text):
        return self.analyze_many([text])[0]

    def close(self):
        if self.engine:
            self.engine.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
