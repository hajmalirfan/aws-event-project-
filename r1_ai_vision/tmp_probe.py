import cv2, numpy as np
from vision.cameras import create_camera
from vision.detector import ObjectDetector, crop_roi
from vision.colors import color_scores, weighted_color_scores

cam = create_camera("webcam:1", width=1280, height=720)
with cam:
    for _ in range(10):
        frame = cam.read()
    cv2.imwrite("debug_frame.png", frame)

det = ObjectDetector(conf=0.5).load()
dets = det.detect(frame)
print("detections:", [(d.label, round(d.confidence,2), d.box) for d in dets[:6]])

skin_count = 0
for d in dets[:6]:
    roi = crop_roi(frame, d.box, pad=0.0, inset=0.15)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    h,s,v = cv2.split(hsv)
    chrom = (s>=60)&(v>=30)
    total = h.size
    print(f"\n{d.label} conf={d.confidence:.2f} box={d.box} roi={roi.shape}")
    print("  chroma%", round(chrom.mean()*100,1), " mean S/V", int(s.mean()), int(v.mean()))
    print("  scores", {k: round(x,3) for k,x in color_scores(roi).items() if x>0.01})
    print("  weighted", {k: round(x,3) for k,x in weighted_color_scores(roi).items() if x>0.01})
    # skin test in YCrCb
    ycc = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
    y,cr,cb = cv2.split(ycc)
    skin = (cr>=133)&(cr<=173)&(cb>=77)&(cb<=127)
    print("  skin% of roi", round(skin.mean()*100,1))
    redmask = cv2.inRange(hsv,(0,60,30),(10,255,255)) | cv2.inRange(hsv,(170,60,30),(180,255,255))
    red = redmask>0
    if red.sum():
        print("  red pixels skin%", round((skin&red).sum()/red.sum()*100,1))
