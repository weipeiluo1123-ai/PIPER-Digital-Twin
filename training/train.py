#!/usr/bin/env python3
"""Train a 6-keypoint PiPER YOLO11-Pose model."""
from __future__ import annotations
import argparse
from pathlib import Path
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--model', default=str(ROOT / 'training/piper-pose.yaml'))
    ap.add_argument('--epochs', type=int, default=100)
    ap.add_argument('--batch', type=int, default=32)
    ap.add_argument('--imgsz', type=int, default=640)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--device', default='0')
    ap.add_argument('--name', default='piper_pose')
    ap.add_argument('--project', default=str(ROOT / 'runs'))
    ap.add_argument('--resume', action='store_true')
    args = ap.parse_args()

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.imgsz,
        workers=args.workers,
        device=args.device,
        amp=True,
        project=args.project,
        name=args.name,
        exist_ok=True,
        pretrained=False,
        optimizer='AdamW',
        lr0=1e-3,
        lrf=0.01,
        cos_lr=True,
        warmup_epochs=3.0,
        fliplr=0.0,
        flipud=0.0,
        mosaic=1.0,
        close_mosaic=10,
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.3,
        degrees=10.0,
        translate=0.08,
        scale=0.35,
        shear=2.0,
        perspective=0.0,
        cache=False,
        plots=True,
        save_period=10,
    )
    metrics = model.val(data=args.data, imgsz=args.imgsz, batch=args.batch, device=args.device)
    print(metrics.results_dict)


if __name__ == '__main__':
    main()
