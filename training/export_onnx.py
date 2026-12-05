#!/usr/bin/env python3
"""Export a trained PiPER pose checkpoint to ONNX for local inference."""
import argparse
from ultralytics import YOLO


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--weights', required=True)
    ap.add_argument('--imgsz', type=int, default=640)
    ap.add_argument('--output', default=None)
    args = ap.parse_args()
    model = YOLO(args.weights)
    out = model.export(format='onnx', imgsz=args.imgsz, opset=12, simplify=True, dynamic=False)
    print('exported', out)


if __name__ == '__main__':
    main()
