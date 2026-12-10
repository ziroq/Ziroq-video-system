import asyncio, json, math, pathlib, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
import edge_tts

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT, ASSETS = ROOT/"out", ROOT/"out"/"scene_assets"
W,H,FPS = 1080,1920,30
BG,CYAN,WHITE,GOLD = (5,9,20),(58,220,255),(245,248,255),(255,211,92)
FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def run(cmd): subprocess.run(cmd,check=True)
def font(size): return ImageFont.truetype(FONT_PATH,size)
def wrap(draw,text,f,max_width):
    lines=[]; line=""
    for word in text.split():
        trial=(line+" "+word).strip()
        if draw.textlength(trial,font=f)<=max_width: line=trial
        else:
            if line: lines.append(line)
            line=word
    if line: lines.append(line)
    return lines
def center(draw,text,y,f,fill,max_width=940,spacing=18):
    lines=wrap(draw,text,f,max_width)
    heights=[draw.textbbox((0,0),s,font=f)[3] for s in lines]
    y-= (sum(heights)+spacing*(len(lines)-1))//2
    for line,h in zip(lines,heights):
        draw.text(((W-draw.textlength(line,font=f))/2,y),line,font=f,fill=fill,stroke_width=3,stroke_fill=(0,0,0))
        y+=h+spacing
def planet(d,cx,cy,r,color):
    for i in range(r,0,-1):
        shade=tuple(max(0,min(255,int(c*(.55+.45*i/r)))) for c in color)
        d.ellipse((cx-i,cy-i,cx+i,cy+i),fill=shade)
def make_scene(scene,index,total):
    img=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(img)
    for k in range(150):
        x=(k*197+index*83)%W; y=(k*311+index*137)%H; r=2 if k%9 else 4
        d.ellipse((x-r,y-r,x+r,y+r),fill=(70,100,135))
    v=index%5
    if v==0:
        planet(d,330,850,210,(25,95,170)); planet(d,790,850,92,(160,160,150))
        d.arc((150,610,970,1090),190,350,fill=CYAN,width=8); d.line((500,850,680,850),fill=GOLD,width=7)
    elif v==1:
        planet(d,340,900,210,(25,95,170)); planet(d,790,900,100,(160,160,150))
        d.line((440,900,700,900),fill=(255,70,70),width=12)
        d.polygon([(700,900),(660,875),(660,925)],fill=(255,70,70))
    elif v==2:
        planet(d,540,880,260,(25,95,170)); d.arc((210,590,870,1180),190,350,fill=CYAN,width=10)
        d.ellipse((490,570,590,670),outline=GOLD,width=10)
    elif v==3:
        planet(d,540,850,235,(25,95,170))
        for j in range(4):
            x=360+j*115; d.rounded_rectangle((x,650,x+55,760),radius=10,outline=GOLD,width=7)
        d.line((540,600,540,450),fill=CYAN,width=10)
    else:
        planet(d,350,880,200,(25,95,170)); planet(d,800,880,105,(160,160,150))
        d.arc((130,600,1000,1170),190,350,fill=GOLD,width=9); d.line((560,880,700,880),fill=CYAN,width=8)
    d.text((70,90),"ZIROQ  /  SCIENCE FILES",font=font(38),fill=CYAN)
    d.text((W-230,95),f"{index+1:02d}/{total:02d}",font=font(36),fill=WHITE)
    d.rounded_rectangle((70,1320,W-70,1740),radius=42,fill=(10,20,38),outline=(35,90,120),width=4)
    center(d,scene["caption"],1445,font(72),GOLD,900)
    center(d,scene["visual"],1620,font(31),WHITE,900,8)
    d.rectangle((70,1810,W-70,1824),fill=(30,55,80))
    d.rectangle((70,1810,70+int((W-140)*(index+1)/total),1824),fill=CYAN)
    return img
async def voice(text,voice,path): await edge_tts.Communicate(text,voice).save(str(path))
def duration(path):
    p=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)],check=True,capture_output=True,text=True)
    return float(p.stdout.strip())
def render(project_path):
    data=json.loads(pathlib.Path(project_path).read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True); ASSETS.mkdir(parents=True,exist_ok=True)
    clips=[]; report={"project_id":data["project_id"],"title":data["title"],"hook":data["hook"],"scene_count":len(data["scenes"]),"scenes":[]}
    for i,scene in enumerate(data["scenes"]):
        still=ASSETS/f"scene_{i+1:02d}.png"; audio=ASSETS/f"voice_{i+1:02d}.mp3"; clip=ASSETS/f"clip_{i+1:02d}.mp4"
        make_scene(scene,i,len(data["scenes"])).save(still)
        asyncio.run(voice(scene["narration"],data.get("voice","en-US-AndrewNeural"),audio))
        seconds=max(2.2,duration(audio)+0.30); frames=math.ceil(seconds*FPS)
        vf=f"zoompan=z='min(zoom+0.0008,1.06)':d={frames}:s={W}x{H}:fps={FPS},format=yuv420p"
        run(["ffmpeg","-y","-hide_banner","-loglevel","error","-loop","1","-i",str(still),"-i",str(audio),
             "-vf",vf,"-af","apad=pad_dur=0.30","-t",f"{seconds:.3f}","-r",str(FPS),
             "-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",
             "-c:a","aac","-b:a","160k",str(clip)])
        clips.append(clip)
        report["scenes"].append({"scene":i+1,"duration_seconds":round(seconds,2),"narration":scene["narration"],"caption":scene["caption"],"visual_brief":scene["visual"]})
    listing=ASSETS/"concat.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in clips),encoding="utf-8")
    final=OUT/"moon_documentary.mp4"
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",str(listing),"-c","copy","-movflags","+faststart",str(final)])
    report["duration_seconds"]=round(duration(final),2); report["format"]=f"{W}x{H} @ {FPS}fps"
    report["visual_method"]="original procedural illustrations with per-shot motion"
    report["paid_video_generation_api_required"]=False
    (OUT/"production_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(f"RENDERED {final} | {report['duration_seconds']} seconds")
if __name__=="__main__": render(sys.argv[1] if len(sys.argv)>1 else "projects/moon_recession/project.json")
