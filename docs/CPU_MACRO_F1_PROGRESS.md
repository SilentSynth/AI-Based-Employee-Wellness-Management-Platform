# Six-emotion DistilBERT: local CPU improvement attempt

## Target and existing evidence

Target: macro F1 >=0.85 on the same six-label, multi-label task. This is a target, not an achieved result or a guaranteed outcome.

The existing model's validation macro F1 is 0.666024; its previously evaluated test result is approximately 0.6591. The deployed clause-evidence variant is approximately 0.6587 on that already-inspected test set. Earlier logistic/margin head changes reached validation macro F1 0.672147 but test macro F1 0.657599, so that candidate was not promoted. Nonlinear residual heads also failed their selection gate. These are reasons to avoid another large head/threshold search against the same validation set.

The original training curve peaked at epoch 2 and then deteriorated while validation loss rose. Training longer without a new intervention is not supported by those results. Class support is also uneven: Joy has 17,220 training positives, whereas Fear and Disgust have 722 and 790. Support imbalance and observed ambiguity are likely contributors; they do not establish an absolute accuracy ceiling.

At the earlier test Joy F1 of 0.844059, reaching macro F1 0.85 would require the other five labels to average approximately 0.8512 if Joy stayed unchanged. The target therefore requires broad improvements in contextual distinctions and rare-emotion coverage, rather than only boosting the already strong Joy output. None of the completed experiments demonstrates that gain. A substantive next data intervention is independently reviewed training examples for weak/overlapping emotions and mixed-emotion language, without copying reviewed validation/test examples into training. A fresh blinded evaluation should retain representative difficult and multi-label inputs; an easier subset or a different metric does not establish the same benchmark.

## CPU feasibility measured on 20 November 2026

The installed PyTorch is CPU-only (2.6.0+cpu); CUDA is unavailable. The machine reports 12 logical processors. Using two math threads and real training batches of 16:

- Updating the top two transformer layers: about 5.79 seconds per batch in the short timing probe, approximately 237 minutes per full training epoch before validation/checkpoint saving.
- Updating all transformer layers: about 6.29 seconds per batch, approximately 257 minutes per epoch before validation/checkpoint saving.

These are estimates from six timed batches after warm-up, not completion-time guarantees. Batch lengths and concurrent application load affect speed. Freezing layers reduces trainable parameters and memory; the measured CPU speed improvement was modest.

## New bounded experiment

`ml.train_improved` now supports `--freeze-lower-layers`, `--cpu-threads` and `--max-steps`. CPU batches use dynamic padding without unnecessary GPU alignment. The next experiment updates the classifier and the top two DistilBERT layers, rather than only refitting a head. It freezes embeddings and the first four layers, uses a fresh optimizer and a lower learning rate. Subsequent CPU runs also sort the complete validation dataset by token length to reduce padding; examples and their labels move together. The initial running probe used original validation order; its recorded result will not be described as a length-bucketed timing result.

The initial probe is limited to 50 optimizer steps at batch size 16. It is a feasibility/validation experiment, not full retraining. Training examples are sampled through the regular seeded training loader; no examples are removed for being difficult and no validation/test labels are inserted into training. Validation uses the complete unchanged 4,953-row split. Test examples are checked only for split separation and hashes during setup, not for candidate selection. The already-inspected test is not a fresh blind benchmark.

From the backend directory:

```powershell
.\.venv\Scripts\python.exe -u -m ml.train_improved `
  --architecture distilbert --taxonomy workplace6 `
  --data ../MoodMentor-Finalise-20261106-122123/data/goemotions `
  --init-model artifacts/distilbert-workplace6-stable `
  --output artifacts/cpu-upper-encoder-probe-20261120 `
  --freeze-lower-layers 4 --cpu-threads 2 `
  --epochs 1 --max-steps 50 --batch-size 16 --gradient-accumulation 1 `
  --learning-rate 5e-6 --weight-cap 3 --weight-power 0.5 `
  --max-length 128 --mixed-precision no
```

Use a fresh output directory for another run. A bounded probe cannot demonstrate that a full run will reach 85%. Do not automatically deploy its checkpoint. Compare validation macro/per-emotion results against the preserved baseline, then freeze a candidate before any further test evaluation. A fresh independent evaluation set is needed for a new blind performance claim after extensive prior test inspection.

Before inspecting this probe's result, the minimum gate for further test evaluation is fixed at an absolute validation macro-F1 gain of 0.005 over 0.666024 (at least 0.671024). A smaller gain does not justify another test evaluation. A qualifying result still needs per-emotion review and is not an automatic deployment or an 85% claim. The production model is preserved regardless of the probe result.

## Verification

Focused training tests include an actual optimizer step verifying that frozen weights remain unchanged while upper encoder/classifier weights update, and validation ordering that retains all examples with the correct labels. Existing class-weight behavior remains covered.

Eight focused training tests and the complete 87-test backend suite passed. The tiny training fixtures in software tests are not model benchmark evidence. The application continued using its original model throughout the experiment.

## Completed result — candidate rejected

| Measure | Result |
|---|---:|
| Baseline validation macro F1 | 0.666024 (66.60%) |
| 50-step upper-encoder candidate | 0.664192 (66.42%) |
| Change | -0.001833 (-0.18 percentage points) |
| Fixed improvement gate | Not passed |
| 85% target | Not achieved |
| Test evaluation for this candidate | Not performed |
| Deployed model changed | No |

The complete validation pass took 622.97 seconds. Training plus validation/checkpointing took 806.86 seconds (about 13.45 minutes), excluding initial model/data loading. All 4,953 validation rows were evaluated. The 50 training steps are not evidence about what a fully trained continuation would achieve; this result rejects the specific bounded probe, not the possibility of future improvements.

Raw comparison: `backend/reports/cpu_upper_encoder_probe_comparison.json`. Run log: `backend/reports/cpu-upper-encoder-probe-20261120.log`. Candidate artifacts: `backend/artifacts/cpu-upper-encoder-probe-20261120/`. Generated reports/models are ignored by Git. No new benchmark score has been substituted for the deployed model's existing test score.

The next substantial experiment should address independently reviewed training coverage and contextual distinctions, then use a predeclared training/selection protocol and independent evaluation. Neither this probe nor earlier head refits supports promising a jump to 85% on the existing benchmark. CPU training remains possible but takes hours for full epochs; the newer length-bucketed validation path can reduce wasted padding in future runs.
