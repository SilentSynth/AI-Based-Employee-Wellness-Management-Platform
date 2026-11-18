# Targeted training-label improvement

The validation audit showed Neutral suppression lowered macro F1, so the current independent prediction and Neutral annotation policy stays unchanged. No automatic label mapping changes are applied.

Use notebooks/MoodMentor_Targeted_Training_Review.ipynb in the existing Colab runtime. Phase A exports up to 500 unique TRAINING examples across Anger/Disgust/Fear, negative-language controls and a random control, shuffled and blinded to original/model labels. Two people review independently. Blank, unsure and disputed rows keep their original labels. Only explicit consensus label changes are imported. Source hashes and review provenance are recorded; training texts/counts and validation/test bytes are preserved. Validation review sheets are not accepted as training corrections.

Phase B trains one DistilBERT candidate with the selected balanced-lr2e5 configuration and same base revision, then compares validation before any test evaluation. It skips test evaluation if validation macro F1 does not increase by more than 0.0005. This is a predefined decision rule, not proof of statistical significance. Existing held-out texts have already been inspected in prior experiments; disclose the limitation.

No human labels are invented. No new training run has been executed locally; the user's six-category data and model reside in Colab. Completed review sheets are necessary to run the correction and comparison stages. No 82%/90% result is promised. The original models and existing notebooks remain available.

CLI: python -m ml.training_review export --data DATA --output NEW_REVIEW_FOLDER
Then, after independent annotation: python -m ml.training_review apply --data DATA --review REVIEW --output NEW_DATA_FOLDER --reviewer-a ID_A --reviewer-b ID_B
