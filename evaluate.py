"""Test the fire model. Example:
python evaluate.py --data data.yaml --negatives no_fire_images
data.yaml needs a 'test:' entry. 'negatives' is a folder of images with NO fire."""
import argparse
from pathlib import Path
from ultralytics import YOLO

p = argparse.ArgumentParser()
p.add_argument("--data", required=True)
p.add_argument("--model", default="models/fire.pt")
p.add_argument("--negatives", help="folder of non-fire images")
p.add_argument("--conf", type=float, default=0.5, help="same value as in Settings")
args = p.parse_args()

model = YOLO(args.model)
box = model.val(data=args.data, split="test", plots=True).box

lines = ["# Fire model evaluation", "", "## Test set",
         "| Class | Precision | Recall | F1 | mAP50 | mAP50-95 |", "|---|---|---|---|---|---|"]
for i, cls in enumerate(box.ap_class_index):
    pr, rc, ap50, ap = box.class_result(i)
    f1 = 2 * pr * rc / (pr + rc) if pr + rc else 0
    lines.append(f"| {model.names[int(cls)]} | {pr:.3f} | {rc:.3f} | {f1:.3f} | {ap50:.3f} | {ap:.3f} |")

if args.negatives:
    images = [f for f in Path(args.negatives).rglob("*") if f.suffix.lower() in (".jpg", ".jpeg", ".png")]
    if not images:
        raise SystemExit("No images found in the negatives folder.")
    fire_ids = [i for i, n in model.names.items() if n.lower() in ("fire", "flame")]
    if not fire_ids:
        raise SystemExit("The model has no class named fire or flame.")
    wrong = [f.name for f in images
             if len(model(str(f), conf=args.conf, classes=fire_ids, verbose=False)[0].boxes)]
    lines += ["", "## False alarms on non-fire images",
              f"- Confidence threshold: {args.conf}",
              f"- Images tested: {len(images)}",
              f"- Wrongly flagged: {len(wrong)} ({100 * len(wrong) / len(images):.1f}%)"]
    lines += [f"  - {name}" for name in wrong]

Path("evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
