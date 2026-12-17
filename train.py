# Run in Google Colab (GPU): !pip install ultralytics   then   !python train.py --data data.yaml
import argparse
from ultralytics import YOLO

p = argparse.ArgumentParser()
p.add_argument("--data", required=True, help="data.yaml of a YOLO-format fire dataset")
p.add_argument("--epochs", type=int, default=50)
args = p.parse_args()

model = YOLO("yolov9s.pt")
model.train(data=args.data, epochs=args.epochs, imgsz=640)
m = model.val()
print(f"precision={m.box.mp:.3f} recall={m.box.mr:.3f} mAP50={m.box.map50:.3f} mAP50-95={m.box.map:.3f}")
print("Copy the best.pt from the runs folder to models/fire.pt")
