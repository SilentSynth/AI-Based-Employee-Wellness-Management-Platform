"""Versioned output taxonomies. Mapping is fixed before examining model errors."""
ORIGINAL_LABELS = ["admiration", "amusement", "anger", "annoyance", "approval", "caring",
    "confusion", "curiosity", "desire", "disappointment", "disapproval", "disgust",
    "embarrassment", "excitement", "fear", "gratitude", "grief", "joy", "love",
    "nervousness", "optimism", "pride", "realization", "relief", "remorse", "sadness", "surprise", "neutral"]
SIX_LABELS = ["joy", "sadness", "anger", "fear", "disgust", "neutral"]
SIX_GROUPS = {
    "joy": ["joy", "amusement", "approval", "excitement", "gratitude", "love", "optimism", "relief", "pride", "admiration", "desire", "caring"],
    "sadness": ["sadness", "disappointment", "embarrassment", "grief", "remorse"],
    "anger": ["anger", "annoyance", "disapproval"],
    "fear": ["fear", "nervousness"], "disgust": ["disgust"], "neutral": ["neutral"]}
EXCLUDED_LABELS = ["surprise", "realization", "confusion", "curiosity"]
TAXONOMIES = {"goemotions28": ORIGINAL_LABELS, "workplace6": SIX_LABELS}
SEMEVAL_REPLACEMENTS = ['love','optimism','anticipation','pessimism','surprise','trust']
for replacement in SEMEVAL_REPLACEMENTS:
    TAXONOMIES[f'semeval6_{replacement}'] = SIX_LABELS[:-1] + [replacement]


def map_labels(labels, taxonomy):
    if isinstance(taxonomy,str) and taxonomy.startswith('semeval6_'):
        raise ValueError('Native SemEval taxonomies require the SemEval preparer; GoEmotions mapping is not defined')
    if taxonomy not in TAXONOMIES or any(label not in ORIGINAL_LABELS for label in labels):
        raise ValueError("Unknown taxonomy or source label")
    if taxonomy == "goemotions28":
        return list(labels)
    return [target for target, source in SIX_GROUPS.items() if set(labels).intersection(source)]


def artifact_labels(metadata):
    taxonomy = metadata.get("taxonomy", "goemotions28")
    if taxonomy not in TAXONOMIES:
        raise ValueError("Unsupported model taxonomy")
    expected = TAXONOMIES[taxonomy]
    if metadata.get("labels", expected) != expected:
        raise ValueError("Model metadata label order differs from its taxonomy")
    return list(expected)
