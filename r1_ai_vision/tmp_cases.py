import numpy as np
from vision.colors import detect_dominant_color
def solid(bgr,s=120):
    im=np.zeros((s,s,3),np.uint8); im[:]=bgr; return im
cases={
 "red dim":(20,20,80),"red shadow":(30,25,110),"navy":(90,50,40),"olive":(30,80,90),
 "white":(235,235,235),"grey":(128,128,128),"beige":(200,220,235),"cream":(200,235,245),
 "orange dim":(40,100,160),"yellow dim":(30,150,150),"green dark":(30,90,30),"blue dark":(100,40,30),
 "purple dark":(100,40,80),
}
for k,v in cases.items():
    print(f"{k:<12} {v} -> {detect_dominant_color(solid(v))}")
