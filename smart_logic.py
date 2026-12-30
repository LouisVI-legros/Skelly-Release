"""Pure local geometry and timing, independent of KDE and Qt."""
from dataclasses import dataclass
from math import hypot,ceil
import random

@dataclass(frozen=True)
class Rect:
    x:int; y:int; w:int; h:int
    @property
    def right(self):return self.x+self.w
    @property
    def bottom(self):return self.y+self.h
    @property
    def center(self):return (self.x+self.w/2,self.y+self.h/2)
    @property
    def area(self):return max(1,self.w*self.h)
    def overlap(self,b):
        return max(0,min(self.right,b.right)-max(self.x,b.x))*max(0,min(self.bottom,b.bottom)-max(self.y,b.y))
    def padded(self,p):return Rect(self.x-p,self.y-p,self.w+2*p,self.h+2*p)
    def at(self,x,y):return Rect(round(x),round(y),self.w,self.h)

@dataclass(frozen=True)
class Obstacle:
    rect:Rect; active:bool=False; dock:bool=False; fullscreen:bool=False

def clamp(v,a,b):return max(a,min(v,max(a,b)))
def fit(r,screen,pad=8):
    return r.at(clamp(r.x,screen.x+pad,screen.right-r.w-pad),clamp(r.y,screen.y+pad,screen.bottom-r.h-pad))

def coverage(r,obs):
    return min(1,sum(r.overlap(o.rect) for o in obs)/r.area)

def risk(r,obs,cursor):
    total=0.
    for o in obs:
        amount=r.overlap(o.rect.padded(6 if o.dock else 2))/r.area
        total+=amount*(16 if o.dock else 6 if o.active else 2.2)
    if cursor:
        d=hypot(r.center[0]-cursor[0],r.center[1]-cursor[1])
        total+=max(0,1-d/max(125,r.w*.85))*2.5
    return total

def candidates(screen,current,obs):
    # Edges of windows plus a bounded grid. Positions never leave usable desktop.
    xs={screen.x+8,screen.right-current.w-8,current.x}
    ys={screen.y+8,screen.bottom-current.h-8,current.y}
    for o in obs[:60]:
        r=o.rect
        xs.update((r.x-current.w-12,r.right+12))
        ys.update((r.y-current.h-12,r.bottom+12))
    for k in range(1,8):
        xs.add(round(screen.x+(screen.w-current.w)*k/8))
    for k in range(1,5):
        ys.add(round(screen.y+(screen.h-current.h)*k/5))
    # Bound workload even on extremely crowded desktops.
    xs=sorted({fit(current.at(x,current.y),screen).x for x in xs})
    ys=sorted({fit(current.at(current.x,y),screen).y for y in ys})
    if len(xs)>32:xs=xs[::ceil(len(xs)/32)]+[xs[-1]]
    if len(ys)>24:ys=ys[::ceil(len(ys)/24)]+[ys[-1]]
    return [current.at(x,y) for x in xs for y in ys]

def best_position(screen,current,obs,cursor,roam=False):
    current=fit(current,screen)
    def score(r):
        distance=hypot(r.x-current.x,r.y-current.y)
        edge=min(r.x-screen.x,screen.right-r.right,r.y-screen.y,screen.bottom-r.bottom)
        return risk(r,obs,cursor)+.00085*distance+.0018*max(0,edge)
    options=candidates(screen,current,obs)
    if roam:
        away=[r for r in options if 80<=hypot(r.x-current.x,r.y-current.y)<=max(300,screen.w*.7) and coverage(r,obs)<.02 and risk(r,obs,cursor)<.7]
        if away:return random.choice(sorted(away,key=score)[:max(1,min(9,len(away)))])
    best=min(options+[current],key=score)
    # Hysteresis prevents shuffling from minor changes.
    return best if score(current)-score(best)>.24 else current

def route(start,target,screen,obs):
    """Prefer a short clear corridor; allow direct travel when no safe corridor exists."""
    def length(points):
        return sum(hypot(b.x-a.x,b.y-a.y) for a,b in zip(points,points[1:]))
    def cost(points):
        total=0.
        for a,b in zip(points,points[1:]):
            d=hypot(b.x-a.x,b.y-a.y)
            steps=max(2,min(12,ceil(d/60)))
            for i in range(1,steps):
                f=i/steps;q=a.at(a.x+(b.x-a.x)*f,a.y+(b.y-a.y)*f)
                total+=risk(q,obs,None)*d/steps
        return length(points)+total*2.7
    base=[start,target]; direct=length(base)
    if not direct:return base
    bends=[start.at(target.x,start.y),start.at(start.x,target.y)]
    for y in (screen.y+12,screen.bottom-start.h-12):
        # two corners create an edge corridor
        bends.append((start.at(start.x,y),start.at(target.x,y)))
    for x in (screen.x+12,screen.right-start.w-12):
        bends.append((start.at(x,start.y),start.at(x,target.y)))
    routes=[base]
    for bend in bends:
        pts=[start]+(list(bend) if isinstance(bend,tuple) else [bend])+[target]
        pts=[fit(p,screen,2) for p in pts]
        if length(pts)<direct*1.65+60:routes.append(pts)
    return min(routes,key=cost)

def point_on_route(points,t):
    lengths=[hypot(b.x-a.x,b.y-a.y) for a,b in zip(points,points[1:])]
    total=sum(lengths)
    if not total:return points[-1]
    d=clamp(t,0,1)*total
    for a,b,n in zip(points,points[1:],lengths):
        if n>0 and d<=n:return a.at(a.x+(b.x-a.x)*d/n,a.y+(b.y-a.y)*d/n)
        d-=n
    return points[-1]

def moto_eligible(start,target):
    dx=abs(target.x-start.x);dy=abs(target.y-start.y)
    # Motorcycles suit horizontal trips, even over a maximized application.
    return dx>=max(130,start.w*.9) and dy<=min(90,dx*.32)

def choose_mode(start,target,obs,rng=random,allow_moto=True,moto_due=True):
    dx=target.x-start.x;dy=target.y-start.y;distance=hypot(dx,dy)
    if allow_moto and moto_due and moto_eligible(start,target):return 'moto'
    path=[start.at(start.x+dx*q,start.y+dy*q) for q in (.25,.5,.75)]
    crosses=any(coverage(r,obs)>.25 for r in path)
    if abs(dy)>130 or (crosses and distance>240):return 'vol'
    if distance<110:return rng.choice(['marche','esquive'])
    if abs(dy)>65:return rng.choice(['saut','levitation','vol'])
    if distance>250:return rng.choice(['course','vol','saut'])
    return rng.choice(['marche','course'])

def parse_snapshot(raw):
    import json
    if not isinstance(raw,str) or len(raw)>32000:raise ValueError('snapshot length')
    obj=json.loads(raw)
    if not isinstance(obj,dict) or not isinstance(obj.get('windows'),list):raise ValueError('snapshot format')
    obs=[]
    for w in obj['windows'][:100]:
        if not isinstance(w,list) or len(w)!=7:continue
        if not all(type(v) in (float,int) and -100000<=v<=100000 for v in w):continue
        x,y,width,height,active,dock,full=map(int,w)
        if width<=0 or height<=0:continue
        obs.append(Obstacle(Rect(x,y,width,height),bool(active),bool(dock),bool(full)))
    return obs

def interpolate(frames,t):
    """Continuous trajectories; sprite index intentionally remains discrete."""
    if not frames:return 0,0,0
    z=clamp(t,0.,1.)*(len(frames)-1);i=min(len(frames)-1,int(z));j=min(len(frames)-1,i+1);v=z-i
    return (i, *(frames[i][k]*(1-v)+frames[j][k]*v for k in ('x','y')))

def trajectory(frames,t,start,target,category,screen,points=None):
    i,x,y=interpolate(frames,t)
    if not frames:return start,i
    f0,f1=frames[0],frames[-1]
    spread=f1['x']-f0['x']
    progress=clamp((x-f0['x'])/spread,0,1) if abs(spread)>.001 else t
    # Subtract baseline altitude so relocation ends exactly at the chosen point.
    arc=(y-(f0['y']*(1-t)+f1['y']*t))*start.h/150
    base=point_on_route(points or [start,target],progress)
    r=base.at(base.x,base.y-arc)
    return fit(r,screen,2),i

def placement(screen,current,obs,cursor,force=False):
    """If there is no free space, prefer a stable bottom edge, never browser chrome."""
    current=fit(current,screen)
    target=best_position(screen,current,obs,cursor)
    if coverage(target,obs)<=.12:
        if force and coverage(current,obs)<=.12:
            return target
        return target
    # In a maximized application every place overlaps, so optimizing overlap alone
    # cannot decide. Bottom corners are explicit fallback destinations.
    bottom=screen.bottom-current.h-20
    corners=[fit(current.at(screen.right-current.w-20,bottom),screen,12),
             fit(current.at(screen.x+20,bottom),screen,12)]
    def score(p):
        return risk(p,obs,cursor)+.0001*hypot(p.x-current.x,p.y-current.y)+(.12 if p==corners[1] else 0)
    preferred=min(corners,key=score)
    # Allow remaining at a good bottom corner (but never in the middle/top).
    if any(hypot(p.x-current.x,p.y-current.y)<35 for p in corners) and score(current)<=score(preferred)+.25:
        return current
    return preferred

def placement_needed(r,screen,obs,cursor):
    return fit(r,screen)!=r or risk(r,obs,cursor)>=.16
