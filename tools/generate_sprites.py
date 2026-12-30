#!/usr/bin/env python3
"""Build original pixel art from primitive shapes; no external assets or network."""
from PIL import Image,ImageDraw,ImageColor
from pathlib import Path
import math,json,argparse
ROOT=Path(__file__).resolve().parents[1]
def frame(w=64,h=64,phase=0,mode='idle',variant=0,accent='#67bdb2'):
    im=Image.new('RGBA',(w,h)); d=ImageDraw.Draw(im)
    dark='#26303b'; bone='#f4e3bf'; shade='#c4aa8a'; shine='#fff5d8'; teal=accent
    tt=phase*math.tau; swing=math.sin(tt); lift=math.cos(tt)
    moto=mode=='moto'; x=w//2; y=h-5
    def line(points,fill,width=1):d.line([(round(a),round(b)) for a,b in points],fill=fill,width=width)
    def rect(b,fill):d.rectangle(tuple(map(round,b)),fill=fill)
    def limb(a,b,c,foot=False):
        line([a,b,c],dark,5);line([a,b,c],shade,3);line([a,b,c],bone,2)
        if foot:rect((c[0]-2,c[1]-1,c[0]+3,c[1]+1),dark);rect((c[0]-1,c[1]-1,c[0]+2,c[1]),bone)
    # Generic trail bike, drawn separately with no real brand identity.
    if moto:
        y=h-14
        for wx in (x-17,x+17):
            d.ellipse((wx-8,h-19,wx+8,h-3),fill=dark);d.ellipse((wx-5,h-16,wx+5,h-6),fill='#59636c')
            d.ellipse((wx-2,h-13,wx+2,h-9),fill='#18242b')
            line([(wx-5,h-11),(wx+5,h-11)],'#adbbc0')
            line([(wx,h-16),(wx,h-6)],'#adbbc0')
        line([(x-17,h-11),(x-7,h-25),(x+8,h-22),(x+17,h-11)],dark,5)
        line([(x-17,h-11),(x-7,h-25),(x+8,h-22),(x+17,h-11)],teal,3)
        rect((x-13,h-29,x+3,h-26),dark);rect((x+1,h-31,x+11,h-24),teal)
        line([(x+17,h-11),(x+10,h-32),(x+6,h-33)],shade,2)
        rect((x+11,h-31,x+15,h-27),'#f8ca74')
        if variant in (4,5,7):
            for i in range(3):d.rectangle((2+i*4,h-12-i*3,5+i*4,h-9-i*3),fill=(150,160,169,100+20*i))
        y=h-28; x-=4
    moving=mode in ('walk','run','dodge'); crouch=mode in ('land','sleep')
    bob=round(abs(swing)*(2+(variant%3))) if moving else round(abs(swing)) if mode in ('idle','dance','float') else 0
    if mode=='jump':bob=round(abs(math.sin(tt*(2 if variant==2 else 1)))*(3+variant))
    body_y=y-15-bob+(2+variant%4 if crouch else 0)
    head_y=body_y-17
    shift=round(swing*2) if mode in ('run','dance','dodge') else 0
    x+=shift
    # legs, hips, ribs and spine
    if moto:
        la=(x-4,body_y+10);lb=(x+5,body_y+15)
        limb(la,(x+4,body_y+15),(x+9,body_y+18),True)
        limb((x+2,body_y+10),(x+10,body_y+15),(x+15,body_y+19),True)
    else:
        stride=(round(swing*(3+variant%3+(3 if mode=='run' else 0))) if moving else 0)
        if mode in ('jump','float','fly'):stride=3+variant; y-=2
        if crouch:y-=1;stride=5
        limb((x-3,body_y+9),(x-5-stride//2,body_y+13),(x-5-stride,y),True)
        limb((x+3,body_y+9),(x+5+stride//2,body_y+13),(x+5+stride,y),True)
    rect((x-5,body_y+6,x+5,body_y+10),dark);rect((x-3,body_y+7,x+3,body_y+9),bone)
    line([(x,body_y-4),(x,body_y+7)],dark,4);line([(x,body_y-4),(x,body_y+7)],bone,2)
    for k in range(3):
        yy=body_y-2+k*3;rect((x-6+k,yy,x+6-k,yy+1),dark);rect((x-5+k,yy,x+5-k,yy),bone)
    # Arms, with an obvious pose change across clip types.
    arm=round(swing*5) if moving else 0
    if moto:
        limb((x-6,body_y-3),(x+4,body_y+1),(x+12,body_y-1))
        limb((x+6,body_y-3),(x+10,body_y),(x+16,body_y-2))
    elif mode in ('wave','dance','fly','jump'):
        limb((x-6,body_y-3),(x-10,body_y-7),(x-12,body_y-12+round(swing*3)))
        limb((x+6,body_y-3),(x+11,body_y-5),(x+13,body_y-8))
    else:
        limb((x-6,body_y-3),(x-9,body_y+2-arm//2),(x-10+arm,body_y+6-arm))
        limb((x+6,body_y-3),(x+9,body_y+2+arm//2),(x+10-arm,body_y+6+arm))
    # Neck scarf and original chibi skull silhouette.
    rect((x-7,body_y-5,x+7,body_y-2),dark);rect((x-6,body_y-5,x+6,body_y-3),teal)
    rect((x+5,body_y-2,x+7,body_y+3),teal)
    yy=head_y
    d.polygon([(x-7,yy),(x+7,yy),(x+7,yy+2),(x+10,yy+2),(x+10,yy+12),(x+7,yy+12),(x+7,yy+16),(x-7,yy+16),(x-7,yy+12),(x-10,yy+12),(x-10,yy+2),(x-7,yy+2)],fill=dark)
    rect((x-7,yy+1,x+7,yy+12),bone);rect((x-9,yy+3,x+9,yy+10),bone)
    rect((x-6,yy+2,x+5,yy+3),shine);rect((x+7,yy+5,x+8,yy+11),shade)
    rect((x-6,yy+12,x+6,yy+15),bone)
    eye=1 if mode=='sleep' or (mode=='idle' and lift<-.94) else 4
    rect((x-7,yy+5,x-3,yy+5+eye),dark);rect((x+2,yy+5,x+6,yy+5+eye),dark)
    if eye>1:
        rect((x-6,yy+6,x-5,yy+6),teal);rect((x+3,yy+6,x+4,yy+6),teal)
    rect((x,yy+9,x+1,yy+10),shade)
    for dx in (-3,0,3):rect((x+dx,yy+13,x+dx,yy+15),shade)
    # Props for mood/accessory scenes.
    if mode=='read':
        rect((x-8,body_y+3,x+8,body_y+12),dark);rect((x-7,body_y+4,x-1,body_y+10),'#dfc99e');rect((x+1,body_y+4,x+7,body_y+10),'#fff0cf')
    if mode=='tea':
        rect((x+8,body_y+3,x+14,body_y+8),teal);rect((x+14,body_y+4,x+16,body_y+6),bone)
    if mode=='umbrella':
        d.polygon([(x-18,yy),(x-11,yy-7),(x,yy-10),(x+11,yy-7),(x+18,yy)],fill=teal);line([(x,yy),(x,body_y+6)],dark,2)
    if mode=='sleep':rect((x-14,y+1,x+14,y+3),'#7188ac')
    if not moto and mode in ('fly','float','dodge','jump','land') and variant in (1,2,3,4):
        angle=(variant*4)*math.sin(tt) if variant!=3 else 14*math.sin(tt)
        im=im.rotate(angle,resample=Image.Resampling.NEAREST,center=(w//2,h//2))
    if moto and variant in (2,3,4):
        angle={2:20,3:-18,4:7}[variant]*math.sin(math.pi*phase)
        im=im.rotate(angle,resample=Image.Resampling.NEAREST,center=(w//2,h-10))
    return im

def atlas(size,cols,rows,fn):
    cw,ch=size;out=Image.new('RGBA',(cw*cols,ch*rows))
    for i in range(cols*rows):
        f=fn(i).resize((cw,ch),Image.Resampling.NEAREST);out.paste(f,((i%cols)*cw,(i//cols)*ch))
    return out

def generate(out,accent):
    out.mkdir(parents=True,exist_ok=True)
    catalog=json.loads((ROOT/'assets/smart-motion.json').read_text())
    def base(i):
        row,col=divmod(i,8)
        modes=['idle','walk','walk','wave','jump','dodge','sleep','read','dance','idle','idle']
        return frame(48,52,col/8,modes[row],row,accent)
    atlas((192,208),8,11,base).save(out/'skelly.png')
    base(0).resize((192,208),Image.Resampling.NEAREST).save(out/'icon.png')
    moods=['idle','sleep','dodge','dodge','tea','dance','sleep','idle','wave','dodge','read','idle']
    atlas((320,320),4,3,lambda i:frame(64,64,0,moods[i],i,accent)).save(out/'life.png')
    scenes=['idle','wave','wave','idle','read','tea','sleep','read','umbrella','dodge','dance','wave','walk','walk','idle','idle']
    atlas((313,313),4,4,lambda i:frame(64,64,0,scenes[i],i,accent)).save(out/'motion.png')
    catmap={'marche':'walk','course':'run','vol':'fly','saut':'jump','levitation':'float','atterrissage':'land','esquive':'dodge','moto':'moto'}
    seen={}
    for a in catalog['animations']:
        c=a['category'];v=seen.get(c,0);seen[c]=v+1
        fs=[frame(64,64,i/16,catmap[c],v,accent).resize((256,256),Image.Resampling.NEAREST) for i in range(16)]
        bb=[f.getbbox() for f in fs];x0=min(b[0] for b in bb);y0=min(b[1] for b in bb);x1=max(b[2] for b in bb);y1=max(b[3] for b in bb)
        a['alpha_bounds']=[x0,y0,x1-x0,y1-y0]
        atlas((256,256),4,4,lambda i:fs[i]).save(out/('smart-'+a['id']+'.png'))
    (out/'smart-motion.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2))
    preview=[frame(64,64,i/8,'walk',0,accent).resize((256,256),Image.Resampling.NEAREST) for i in range(8)]
    return preview
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT/'assets');p.add_argument('--accent',default='#67bdb2');p.add_argument('--preview',type=Path)
    a=p.parse_args();ImageColor.getrgb(a.accent);fs=generate(a.out,a.accent)
    if a.preview:fs[0].save(a.preview,save_all=True,append_images=fs[1:],duration=120,loop=0,disposal=2)
