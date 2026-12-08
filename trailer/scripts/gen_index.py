import json
scenes=[("s01",0,4),("s02",4,12),("s03",16,6),("s04",22,4),("s05",26,8),("s06",34,8),("s07",42,6),("s08",48,6),("s09",54,10),("s10",64,6)]
TOTAL=70
sfx=[("blip",0.05)]
sfx+=[("click",4+t) for t in [1.2,2.4,3.3,5.2,5.7,6.1,7.0,7.9,8.4,9.6]]
sfx+=[("whoosh",16.1),("pop",17.0)]
sfx+=[("click",22.5),("blip",23.9)]
sfx+=[("blip",26+t) for t in [1.9,3.7,4.5]]
sfx+=[("blip",42+t) for t in [0,0.55,1.5,2.05,3,3.55,4.5,5.05]]
sfx+=[("blip",48.4),("whoosh",49.3)]+[("pop",48+2.4+0.25*i) for i in range(4)]
sfx+=[("pop",54+1.4+0.32*i) for i in range(5)]
sfx+=[("whoosh",63.7)]
hosts="\n".join(f'''      <div id="{s}" data-composition-id="{s}" data-composition-src="compositions/{s}.html" data-start="{a}" data-duration="{d}" data-track-index="1" data-track-kind="graphics" data-width="1920" data-height="1080"></div>''' for s,a,d in scenes)
vol={"click":0.7,"blip":0.8,"whoosh":0.6,"pop":0.7}
dur={"click":0.06,"blip":0.34,"whoosh":0.7,"pop":0.12}
ends=[]
def lane(t,k):
    for i,e in enumerate(ends):
        if e<=t: ends[i]=t+dur[k]; return i
    ends.append(t+dur[k]); return len(ends)-1
aud=[]
for i,(k,t) in enumerate(sfx):
    aud.append(f'      <audio id="fx{i:02d}" class="clip" src="assets/audio/{k}.wav" data-start="{t:.2f}" data-duration="{dur[k]}" data-track-index="{3+lane(t,k)}" data-volume="{vol[k]}"></audio>')
html=f'''<!doctype html>
<html lang="es">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <title>ALC Connect · tráiler</title>
    <script src="assets/gsap.min.js"></script>
    <script src="assets/data.js"></script>
    <script src="assets/helpers.js"></script>
    <link rel="stylesheet" href="assets/common.css" />
    <style>
      html, body {{ margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #f5f7fb; }}
      #root {{ width: 100%; height: 100%; position: relative; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
{hosts}
      <audio id="music" class="clip" src="assets/audio/music.m4a" data-start="0" data-duration="{TOTAL}" data-track-index="2" data-volume="0.8"></audio>
{chr(10).join(aud)}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
'''
open(__import__('os').path.join(__import__('os').path.dirname(__file__),'..','index.html'),'w').write(html)
print(len(sfx))
