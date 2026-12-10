import json,pathlib
from PIL import Image,ImageDraw,ImageFont
ROOT=pathlib.Path(__file__).resolve().parents[1]
data=json.loads((ROOT/"projects/moon_recession/project.json").read_text(encoding="utf-8"))
W,H=1280,720; img=Image.new("RGB",(W,H),(4,8,18)); d=ImageDraw.Draw(img)
for i in range(180):
 x=(i*173)%W; y=(i*293)%H; d.ellipse((x,y,x+3,y+3),fill=(100,130,160))
d.ellipse((80,145,610,675),fill=(20,85,155),outline=(70,205,255),width=8)
d.ellipse((690,175,1040,525),fill=(160,160,150),outline=(225,225,215),width=5)
d.arc((100,100,1110,650),190,350,fill=(65,210,255),width=9); d.line((590,350,690,350),fill=(255,210,70),width=8)
fp="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f1=ImageFont.truetype(fp,68); f2=ImageFont.truetype(fp,110)
d.rounded_rectangle((650,35,1230,150),radius=24,fill=(8,15,30),outline=(70,210,255),width=4)
d.text((680,52),"THE MOON IS",font=f1,fill=(255,255,255),stroke_width=3,stroke_fill=(0,0,0))
d.rounded_rectangle((650,540,1230,680),radius=24,fill=(255,205,55))
d.text((690,550),data["thumbnail_text"],font=f2,fill=(5,9,20),stroke_width=2,stroke_fill=(255,255,255))
out=ROOT/"out"/"thumbnail.png"; out.parent.mkdir(exist_ok=True); img.save(out); print(f"THUMBNAIL {out}")
