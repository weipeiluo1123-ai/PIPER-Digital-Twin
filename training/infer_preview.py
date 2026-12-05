#!/usr/bin/env python3
"""Run a pose checkpoint on first frames of the 16 PiPER videos and make a contact sheet."""
import argparse
from pathlib import Path
import cv2
from PIL import Image, ImageDraw
from ultralytics import YOLO

NAMES = ['base', 'shoulder', 'elbow', 'wrist', 'tool', 'tip']

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--weights', required=True)
    ap.add_argument('--videos', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--conf', type=float, default=0.15)
    args = ap.parse_args()
    model = YOLO(args.weights)
    videos = sorted(Path(args.videos).glob('*.mp4'))
    tiles = []
    for vi, vp in enumerate(videos):
        cap = cv2.VideoCapture(str(vp)); ok, frame = cap.read(); cap.release()
        if not ok: continue
        frame = cv2.resize(frame, (640, 640))
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        r = model.predict(rgb, imgsz=640, conf=args.conf, verbose=False)[0]
        im = Image.fromarray(rgb); d = ImageDraw.Draw(im)
        if r.boxes is not None and len(r.boxes):
            b = r.boxes.xyxy[0].tolist(); d.rectangle(b, outline=(0,255,0), width=2)
        if r.keypoints is not None and len(r.keypoints):
            pts = r.keypoints.xy[0].tolist()
            for i, (x, y) in enumerate(pts):
                d.ellipse((x-4, y-4, x+4, y+4), outline=(255,0,0), width=2)
                d.text((x+5, y-10), NAMES[i] if i < 6 else str(i), fill=(255,0,0))
        d.rectangle((0,0,150,22), fill=(0,0,0)); d.text((5,5), f'video_{vi:02d}', fill=(255,255,0))
        tiles.append(im)
    cols = 4; rows = (len(tiles)+cols-1)//cols
    sheet = Image.new('RGB',(cols*320,rows*320),(0,0,0))
    for i,im in enumerate(tiles):
        sheet.paste(im.resize((320,320)),((i%cols)*320,(i//cols)*320))
    sheet.save(args.out)
    print('wrote', args.out, len(tiles))

if __name__ == '__main__':
    main()
