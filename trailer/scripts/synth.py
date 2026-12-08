import numpy as np, wave, sys
SR=48000; BPM=120; BEAT=60/BPM; DUR=70.0
N=int(SR*DUR); out=np.zeros((N,2))
t_all=np.arange(N)/SR
rng=np.random.default_rng(7)
def add(sig,start,gain=1.0,pan=0.0):
    i=int(start*SR); j=min(N,i+len(sig))
    if i>=N: return
    s=sig[:j-i]*gain
    out[i:j,0]+=s*(1-max(0,pan)); out[i:j,1]+=s*(1+min(0,pan))
def env(n,a,d):
    t=np.arange(n)/SR; return np.minimum(1,t/max(a,1e-4))*np.exp(-t/d)
def kick():
    n=int(.45*SR); t=np.arange(n)/SR; f=48+110*np.exp(-t*28)
    return np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*7)
def hat(open_=False):
    n=int((.18 if open_ else .05)*SR); x=rng.standard_normal(n); x=np.diff(np.concatenate([[0],x]))
    return x*env(n,.001,.06 if open_ else .012)*.35
def clap():
    n=int(.25*SR); x=rng.standard_normal(n); e=env(n,.001,.07)
    for k in (0.01,0.02): e[int(k*SR):]+=env(n-int(k*SR),.001,.01)*.6
    return np.convolve(x,[1,-.6],'same')*e*.45
def tone(freq,dur,wave_='saw',a=.01,d=.3,detune=0.0):
    n=int(dur*SR); t=np.arange(n)/SR; y=0
    for dt in ([0] if not detune else [-detune,0,detune]):
        ph=(freq*(1+dt))*t
        y=y+(2*(ph%1)-1 if wave_=='saw' else np.sin(2*np.pi*ph))
    y/= (1 if not detune else 3)
    rel=np.clip((dur-t)/0.08,0,1)
    return y*np.minimum(1,t/a)*np.exp(-t/d)*rel
def lp(x,a=0.08):
    y=np.zeros_like(x); acc=0
    # simple one-pole
    from itertools import accumulate
    y=np.empty_like(x); s=0.0
    aa=np.broadcast_to(np.asarray(a,float),x.shape)
    for i in range(len(x)): s+=aa[i]*(x[i]-s); y[i]=s
    return y
def note(n): return 440*2**((n-69)/12)
# chords Am F C G  (A3 F3 C4 G3 roots)
prog=[(57,[57,60,64]),(53,[53,57,60]),(48,[52,55,60]),(55,[55,59,62])]
BAR=4*BEAT
nbars=int(DUR/BAR)+1
# pad (whole film, quieter at start)
for b in range(nbars):
    root,ch=prog[b%4]; st=b*BAR
    pad=sum(tone(note(m),BAR,'saw',a=.4,d=6,detune=.004) for m in ch)/3
    g=0.10 if st<4 else 0.13
    if 16<=st<16.5: g=0.05
    add(lp(pad,0.05),st,g)
# bass 8ths from bar at 4s
for b in range(nbars):
    st=b*BAR
    if st<4: continue
    root,_=prog[b%4]
    for k in range(8):
        tt=st+k*BEAT/2
        if 15.75<=tt<16.5 or tt>=69: continue
        add(lp(tone(note(root-12),BEAT/2*0.9,'saw',a=.005,d=.25),0.12),tt,0.28)
# drums
nb=int(DUR/BEAT)
for k in range(nb):
    tt=k*BEAT
    if tt>=68.5: break
    if 15.75<=tt<16.5: continue
    if tt>=1.0: add(kick(),tt,0.9 if tt>=4 else 0.5)
    if tt>=4:
        add(hat(),tt+BEAT/2,0.8,pan=.3)
        if (k%2)==1 and tt>=16.5: add(clap(),tt,0.8)
        if 10<=tt<15.75 or 54<=tt<64:  # 16ths build / lift
            add(hat(),tt+BEAT/4,0.5,pan=-.3); add(hat(),tt+3*BEAT/4,0.5,pan=-.3)
# riser into 16.5
n=int(1.5*SR); x=rng.standard_normal(n); t=np.arange(n)/SR
add(lp(x,0.02+0.3*(t/1.5)**2)*(t/1.5)**2*0.6,14.5,0.5)
# final hit at 64 and 70 fade
add(kick(),64,1.0); add(clap(),64,1.0)
fade=np.clip((DUR-t_all)/3.0,0,1)[:,None]; out*=fade
fadein=np.clip(t_all/0.4,0,1)[:,None]; out*=fadein
out/=np.max(np.abs(out))*1.12
def save(path,x):
    x=np.atleast_2d(x.T).T if x.ndim==1 else x
    if x.ndim==1: x=np.stack([x,x],1)
    d=(np.clip(x,-1,1)*32767).astype('<i2')
    w=wave.open(path,'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(d.tobytes()); w.close()
save(sys.argv[1]+'/music.wav',out)
# sfx
def st(x): return np.stack([x,x],1)
n=int(.06*SR); t=np.arange(n)/SR
click=(rng.standard_normal(n)*np.exp(-t*220)*.5+np.sin(2*np.pi*2200*t)*np.exp(-t*300)*.5)
save(sys.argv[1]+'/click.wav',st(click*.8))
n=int(.34*SR); t=np.arange(n)/SR
blip=0.55*np.sin(2*np.pi*880*t)*np.exp(-24*t)+0.45*(t>.052)*np.sin(2*np.pi*1318.5*(t-.052))*np.exp(-24*np.clip(t-.052,0,None))
save(sys.argv[1]+'/blip.wav',st(blip*.6))
n=int(.7*SR); t=np.arange(n)/SR; x=rng.standard_normal(n)
wh=lp(x,0.03)*np.sin(np.pi*t/.7)**2
save(sys.argv[1]+'/whoosh.wav',st(wh/np.max(np.abs(wh))*.5))
n=int(.12*SR); t=np.arange(n)/SR
pop=np.sin(2*np.pi*(300+900*np.exp(-t*40))*t)*np.exp(-t*30)
save(sys.argv[1]+'/pop.wav',st(pop*.6))
print('ok')
