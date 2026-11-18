"""Blinded training review and consensus corrections; holdouts are never edited."""
import argparse
import csv
import json
import random
import shutil
from pathlib import Path
from app.nlp.taxonomy import SIX_LABELS
from ml.data import read_rows, write_rows, file_hash, fingerprint, assert_disjoint

FIELDS = ["row", "text_hash", "text", "reviewer_labels", "notes"]


def load_data(root):
    root = Path(root)
    splits = {split: read_rows(root / f"{split}.jsonl", SIX_LABELS) for split in ["train", "validation", "test"]}
    assert_disjoint(splits)
    return splits


def new_folder(path):
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError("Choose a new empty output folder")
    path.mkdir(parents=True, exist_ok=True)
    return path


def export_review(data, output, per_group=100, seed=42):
    if per_group < 1:
        raise ValueError("per_group must be positive")
    root = Path(data)
    splits = load_data(root)
    rows = splits["train"]
    rng = random.Random(seed)
    pools = {label: [i for i,r in enumerate(rows) if label in r["labels"]] for label in ["anger","disgust","fear"]}
    # Hard-negative candidates are identified from training text only, not from held-out mistakes.
    pools["negative_wording_without_anger"] = [i for i,r in enumerate(rows)
        if "anger" not in r["labels"] and any(word in r["text"].lower().split() for word in ["damn","awful","hate","sucks","worst","weird"])]
    pools["random_control"] = list(range(len(rows)))
    indices = set()
    groups = {}
    for name,pool in pools.items():
        selected = rng.sample(pool, min(len(pool), per_group))
        indices.update(selected); groups[name] = len(selected)
    indices = sorted(indices)
    rng.shuffle(indices)  # Reviewers do not see the sampling group, original labels or model predictions.
    records = [{"row":i,"text_hash":fingerprint(rows[i]["text"]),"text":rows[i]["text"],"reviewer_labels":"","notes":""} for i in indices]
    out = new_folder(output)
    for name in ["reviewer_a.csv", "reviewer_b.csv"]:
        with (out / name).open("w",encoding="utf-8-sig",newline="") as handle:
            writer=csv.DictWriter(handle,fieldnames=FIELDS);writer.writeheader();writer.writerows(records)
    record = {"taxonomy":"workplace6","split":"train","seed":seed,"groups":groups,"rows":len(indices),
        "selected_indices":indices,"data_hashes":{s:file_hash(root/f"{s}.jsonl") for s in splits},
        "instructions":"Label independently using | between all expressed categories. Use unsure for ambiguous text. Never inspect the other review before completing your own. No automatic labels or text edits."}
    (out / "review_manifest.json").write_text(json.dumps(record,indent=2),encoding="utf-8")
    (out / "README.txt").write_text("Five emotions plus Neutral. Enter joy|fear, sadness, etc. Keep mixed emotions. Neutral may coexist with another emotion under the unchanged annotation policy. Use unsure if context is insufficient. Reviewers must be distinct people and label independently. Do not inspect model predictions or edit rows/text/hashes. These are TRAINING examples only. Validation review sheets cannot be used here.",encoding="utf-8")
    return record


def parse_labels(value):
    value=value.strip().lower()
    if not value or value=="unsure": return None
    labels=[label.strip() for label in value.split("|")]
    if len(labels)!=len(set(labels)) or any(label not in SIX_LABELS for label in labels):
        raise ValueError("Use unique six-category labels separated by |, or unsure")
    return [label for label in SIX_LABELS if label in labels]


def apply_review(data, review_dir, output, reviewer_a, reviewer_b):
    if not reviewer_a.strip() or not reviewer_b.strip() or reviewer_a.strip().casefold()==reviewer_b.strip().casefold():
        raise ValueError("Two distinct reviewer identifiers are required")
    root,review=Path(data),Path(review_dir)
    splits=load_data(root)
    manifest=json.loads((review/"review_manifest.json").read_text(encoding="utf-8"))
    if manifest.get("split")!="train" or manifest.get("taxonomy")!="workplace6":
        raise ValueError("Only a training-review package is accepted")
    for split in splits:
        if manifest["data_hashes"][split]!=file_hash(root/f"{split}.jsonl"):
            raise ValueError("Source data changed since review export")
    def load_sheet(name):
        with (review/name).open(encoding="utf-8-sig",newline="") as handle: rows=list(csv.DictReader(handle))
        result={}
        for row in rows:
            index=int(row["row"])
            if index in result or index not in manifest["selected_indices"]:
                raise ValueError("Duplicate or unexpected review row")
            original=splits["train"][index]
            if row["text"]!=original["text"] or row["text_hash"]!=fingerprint(original["text"]):
                raise ValueError("Review text/hash changed; do not import validation or test examples")
            result[index]=parse_labels(row["reviewer_labels"])
        if set(result)!=set(manifest["selected_indices"]): raise ValueError("Review rows are missing")
        return result
    a,b=load_sheet("reviewer_a.csv"),load_sheet("reviewer_b.csv")
    updated=[dict(row) for row in splits["train"]]
    changes=[];pending=[];agreed=0
    for index in manifest["selected_indices"]:
        if a[index] is None or b[index] is None or a[index]!=b[index]:
            pending.append(index);continue
        agreed+=1
        if set(a[index])!=set(updated[index]["labels"]):
            changes.append({"row":index,"text_hash":fingerprint(updated[index]["text"]),"before":updated[index]["labels"],"after":a[index]})
            updated[index]={**updated[index],"labels":a[index]}
    if not changes: raise ValueError("No consensus corrections. Keep the existing dataset; do not retrain without a justified change")
    out=new_folder(output)
    write_rows(out/"train.jsonl",updated)
    for split in ["validation","test"]: shutil.copyfile(root/f"{split}.jsonl",out/f"{split}.jsonl")
    assert_disjoint({"train":updated,"validation":splits["validation"],"test":splits["test"]})
    original=json.loads((root/"manifest.json").read_text(encoding="utf-8")) if (root/"manifest.json").exists() else {}
    provenance={"reviewer_a":reviewer_a,"reviewer_b":reviewer_b,"review_manifest_sha256":file_hash(review/"review_manifest.json"),
        "sheet_sha256":{name:file_hash(review/name) for name in ["reviewer_a.csv","reviewer_b.csv"]},
        "consensus_rows":agreed,"changed_rows":len(changes),"pending_rows":pending,"changes":changes,
        "original_hashes":manifest["data_hashes"],"result_hashes":{s:file_hash(out/f"{s}.jsonl") for s in splits},
        "rule":"Only agreed human corrections modify training labels; all texts and row counts retained; holdout bytes unchanged"}
    (out/"manifest.json").write_text(json.dumps({**original,"taxonomy":"workplace6","labels":SIX_LABELS,"training_review":provenance},indent=2),encoding="utf-8")
    (out/"corrections.json").write_text(json.dumps(provenance,indent=2),encoding="utf-8")
    return provenance


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest="command",required=True)
    export=sub.add_parser("export");export.add_argument("--data",required=True);export.add_argument("--output",required=True);export.add_argument("--per-group",type=int,default=100)
    apply=sub.add_parser("apply");apply.add_argument("--data",required=True);apply.add_argument("--review",required=True);apply.add_argument("--output",required=True);apply.add_argument("--reviewer-a",required=True);apply.add_argument("--reviewer-b",required=True)
    args=p.parse_args()
    result=export_review(args.data,args.output,args.per_group) if args.command=="export" else apply_review(args.data,args.review,args.output,args.reviewer_a,args.reviewer_b)
    print(json.dumps({k:v for k,v in result.items() if k not in ["changes","selected_indices"]},indent=2))


if __name__=="__main__":main()
