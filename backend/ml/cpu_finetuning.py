"""CPU continuation policy for an already fine-tuned DistilBERT checkpoint."""
def length_ordered_evaluation(dataset):
    """Keep every example/label together while reducing padding during CPU eval."""
    column='__evaluation_token_length'
    if column in dataset.column_names:
        raise ValueError('Reserved evaluation length column already exists')
    return dataset.add_column(column,[len(ids) for ids in dataset['input_ids']]).sort(column).remove_columns(column)


def configure_trainable_layers(model, frozen_layers=0):
    if not isinstance(frozen_layers,int) or isinstance(frozen_layers,bool) or frozen_layers < 0:
        raise ValueError('Frozen layer count must be a nonnegative integer')
    if not frozen_layers:
        return {'frozen_transformer_layers':0,'trainable_parameters':sum(p.numel() for p in model.parameters() if p.requires_grad)}
    if not hasattr(model,'distilbert'):
        raise ValueError('Partial encoder continuation requires DistilBERT')
    layers=model.distilbert.transformer.layer
    if frozen_layers >= len(layers):
        raise ValueError('Keep at least one transformer layer trainable; head-only fitting was already tested')
    for parameter in model.parameters(): parameter.requires_grad_(True)
    for parameter in model.distilbert.embeddings.parameters(): parameter.requires_grad_(False)
    for layer in layers[:frozen_layers]:
        for parameter in layer.parameters(): parameter.requires_grad_(False)
    return {'frozen_transformer_layers':frozen_layers,'embeddings_frozen':True,
            'trainable_parameters':sum(p.numel() for p in model.parameters() if p.requires_grad)}
