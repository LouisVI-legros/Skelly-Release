"""Install data-only character packs. Validate and re-encode PNGs; never run pack code."""
import json,shutil,tempfile,uuid
from pathlib import Path
from PIL import Image,ImageOps

def selected_base(settings,data,base):
    value=settings.get('character_pack','')
    try:
        if str(uuid.UUID(value))!=value:return base
        p=Path(data)/'characters'/value
        if p.is_dir() and not p.is_symlink():return p
    except (ValueError,TypeError,AttributeError):pass
    return base

def import_pack(folder,data,base):
    folder=Path(folder)
    if (folder/'assets').is_dir():folder=folder/'assets'
    manifest=json.loads((Path(base)/'assets/smart-motion.json').read_text())
    sizes={'skelly.png':(1536,2288),'icon.png':(192,208),'life.png':(1280,960),'motion.png':(1252,1252)}
    sizes.update({'smart-'+a['id']+'.png':(1024,1024) for a in manifest['animations']})
    parent=Path(data)/'characters';parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    ident=str(uuid.uuid4());dest=parent/ident
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        target=Path(tmp)/'assets';target.mkdir()
        for name,size in sizes.items():
            src=folder/name
            if src.is_symlink() or not src.is_file() or src.stat().st_size>8*1024*1024:raise ValueError('Missing or oversized PNG: '+name)
            with Image.open(src) as image:
                if image.format!='PNG' or image.size!=size:raise ValueError('Incorrect PNG size: '+name+' '+str(size))
                image=image.convert('RGBA')
                if image.getbbox() is None:raise ValueError('Blank image: '+name)
                image.save(target/name,format='PNG')
        for a in manifest['animations']:
            with Image.open(target/('smart-'+a['id']+'.png')) as im:
                b=[im.crop((i%4*256,i//4*256,(i%4+1)*256,(i//4+1)*256)).getbbox() for i in range(16)]
                if any(v is None for v in b):raise ValueError('Blank motion frame: '+a['id'])
                x=min(v[0] for v in b);y=min(v[1] for v in b);a['alpha_bounds']=[x,y,max(v[2] for v in b)-x,max(v[3] for v in b)-y]
        (target/'smart-motion.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
        dest.mkdir(mode=0o700)
        try:shutil.move(target,dest/'assets')
        except Exception:shutil.rmtree(dest);raise
    return ident

def import_avatar(file,data,base):
    """Build a motion-compatible pack from one user-chosen image.
    Single images cannot express articulated limb poses; full sprite packs can."""
    import math
    file=Path(file)
    if not file.is_file() or file.stat().st_size>8*1024*1024:raise ValueError("Invalid or oversized image")
    with Image.open(file) as raw:
        if raw.format!="PNG" or max(raw.size)>2048:raise ValueError("Use a PNG up to 2048 × 2048")
        original=raw.convert("RGBA")
    if original.getbbox() is None:raise ValueError("Empty image")
    original=original.crop(original.getbbox())
    catalog=json.loads((Path(base)/"assets/smart-motion.json").read_text())
    def make_atlas(cw,ch,cols,rows,fn):
        out=Image.new("RGBA",(cw*cols,ch*rows))
        for i in range(cols*rows):
            j=fn(i);out.alpha_composite(j,((i%cols)*cw,(i//cols)*ch))
        return out
    def cell(w,h,i,kind="idle"):
        # Keep a generous transparent margin to avoid clipping rotated sprites.
        angle=(4 if kind in ("walk","marche","course","esquive","moto") else 8)*math.sin(i*math.tau/16)
        pic=ImageOps.contain(original,(int(w*.72),int(h*.72)),Image.Resampling.NEAREST)
        pic=pic.rotate(angle,Image.Resampling.NEAREST,expand=True)
        jump=round(abs(math.sin(i*math.tau/16))*h*.055)
        c=Image.new("RGBA",(w,h));c.alpha_composite(pic,((w-pic.width)//2,h-pic.height-6-jump))
        return c
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        make_atlas(192,208,8,11,lambda i:cell(192,208,i%8,"walk")).save(tmp/"skelly.png")
        cell(192,208,0).save(tmp/"icon.png")
        make_atlas(320,320,4,3,lambda i:cell(320,320,i)).save(tmp/"life.png")
        make_atlas(313,313,4,4,lambda i:cell(313,313,i)).save(tmp/"motion.png")
        for a in catalog["animations"]:
            make_atlas(256,256,4,4,lambda i:cell(256,256,i,a["category"])).save(tmp/("smart-"+a["id"]+".png"))
        return import_pack(tmp,data,base)

def character_menu(owner,menu,data,base):
    from PyQt6.QtWidgets import QFileDialog,QMessageBox
    sub=menu.addMenu('Character / Personnage')
    def import_it():
        directory=QFileDialog.getExistingDirectory(owner,'Choose a character pack folder')
        if not directory:return
        try:
            ident=import_pack(directory,data,base)
            owner.settings['character_pack']=ident;owner.save()
            QMessageBox.information(owner,'Character ready','Restart Skelly to load the new character.')
        except (OSError,ValueError) as exc:QMessageBox.warning(owner,'Invalid character',str(exc))
    def avatar():
        path,_=QFileDialog.getOpenFileName(owner,'Choose a character PNG','','PNG (*.png)')
        if not path:return
        try:
            owner.settings['character_pack']=import_avatar(path,data,base);owner.save()
            QMessageBox.information(owner,'Character ready','Restart to load your character. Single-PNG mode uses simple motion; use a full pack for articulated poses.')
        except (OSError,ValueError) as exc:QMessageBox.warning(owner,'Invalid character',str(exc))
    def reset():
        owner.settings.pop('character_pack',None);owner.save()
        QMessageBox.information(owner,'Default character','Restart Skelly to restore the skeleton.')
    sub.addAction('Import a character PNG…',avatar)
    sub.addAction('Import custom character pack…',import_it)
    sub.addAction('Restore default skeleton',reset)
