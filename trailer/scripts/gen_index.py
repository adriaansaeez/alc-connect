import json
scenes=[("s01",0,3.25),("s02",3.25,9),("s03",12.25,15),("s07",27.25,6),("s09",33.25,12),("s10",45.25,5.75)]
TOTAL=51
sfx=[("click",0.42),("blip",2.05)]
sfx+=[("click",3.25+t*0.75) for t in [1,2,3,4,4.5,5,6,7,8,9]]
C=12.25
sfx+=[("blip",C+t) for t in [0.75,1.5,3.75,6.0,6.75,9.0,9.75,13.5]]
sfx+=[("pop",C+t) for t in [3.0,5.25,8.0,11.6,12.2]]+[("click",C+10.5),("whoosh",C+10.85)]
sfx+=[("blip",27.25+t) for t in [0,0.45,1.5,1.95,3,3.45,4.5,4.95]]
M=33.25
sfx+=[("pop",M+t) for t in [0.3,0.5,0.7,0.9]]+[("whoosh",M+3.5)]
sfx+=[("pop",M+3.75+(1.4+0.32*i)/1.18) for i in range(5)]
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
