"""Trusted-by-user Skelly package format: bounded ZIP, checksums, no installer execution."""
from pathlib import Path,PurePosixPath
from zipfile import ZipFile
from datetime import datetime
import hashlib,json,os,shutil,tempfile,stat
MAX_TOTAL=64*1024*1024
MAX_FILES=60
def sha(data):return hashlib.sha256(data).hexdigest()
def valid_name(name):
    if not isinstance(name,str) or "\\" in name or name.startswith("/") or "\x00" in name:return False
    p=PurePosixPath(name)
    if p.as_posix()!=name or any(part in (".","..") or part.startswith(".") for part in p.parts):return False
    return (len(p.parts)==1 and p.suffix in (".py",".md",".json")) or (len(p.parts)==2 and p.parts[0]=="assets" and p.suffix in (".png",".json",".webp"))

def inspect_package(package,app):
    app=Path(app)
    try:
        with ZipFile(package) as z:
            infos=z.infolist()
            if len(infos)>MAX_FILES+5 or sum(i.file_size for i in infos)>MAX_TOTAL:raise ValueError("Paquet trop volumineux.")
            if len({i.filename for i in infos})!=len(infos):raise ValueError("Entrées ZIP en double.")
            info=z.getinfo("skelly-update.json")
            if info.file_size>100_000:raise ValueError("Manifeste trop volumineux.")
            manifest=json.loads(z.read(info))
            if manifest.get("format")!="skelly-update-v1":raise ValueError("Ce fichier n'est pas une mise à jour compatible avec le centre.")
            files=manifest.get("files",{})
            base=manifest.get("base",{})
            if not isinstance(files,dict) or not files or len(files)>MAX_FILES or not isinstance(base,dict) or "skelly.py" not in base:raise ValueError("Manifeste invalide.")
            result={}
            for name,digest in files.items():
                if not valid_name(name):raise ValueError("Chemin de fichier non autorisé.")
                item=z.getinfo("payload/"+name)
                if stat.S_ISLNK(item.external_attr>>16):raise ValueError("Lien symbolique interdit.")
                data=z.read(item)
                if sha(data)!=digest:raise ValueError("Somme de contrôle incorrecte : "+name)
                if name.endswith(".py"):compile(data,name,"exec")
                dest=app/name
                if dest.is_symlink() or any(p.is_symlink() for p in dest.parents if p!=app.parent and p.is_relative_to(app)):raise ValueError("Chemin local non autorisé.")
                result[name]=data
            for name,accepted in base.items():
                if not valid_name(name) or not isinstance(accepted,list) or not (app/name).is_file() or sha((app/name).read_bytes()) not in accepted:
                    raise ValueError("Version de départ incompatible : "+str(name))
            return {"name":str(manifest.get("name","Mise à jour Skelly")),"version":str(manifest.get("version","")),"files":result}
    except (OSError,KeyError,TypeError,json.JSONDecodeError,SyntaxError) as exc:raise ValueError("Paquet illisible ou incompatible : "+str(exc)) from exc

def apply_package(package,app,backup_root):
    app=Path(app);backup_root=Path(backup_root)
    info=inspect_package(package,app)
    backup=backup_root/datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True,mode=0o700)
    changed=[]
    try:
        for name,data in info["files"].items():
            dest=app/name
            if dest.is_file() and sha(dest.read_bytes())==sha(data):continue
            if not dest.parent.is_dir():dest.parent.mkdir(parents=True,exist_ok=True)
            existed=dest.exists()
            if existed:
                old=backup/name;old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dest,old)
            fd,tmp=tempfile.mkstemp(dir=dest.parent,prefix=".skelly-update-")
            try:
                with os.fdopen(fd,"wb") as f:f.write(data)
                os.chmod(tmp,0o644);os.replace(tmp,dest)
                changed.append((name,existed))
            finally:
                if os.path.exists(tmp):os.unlink(tmp)
    except Exception:
        for name,existed in reversed(changed):
            dest=app/name
            if existed:shutil.copy2(backup/name,dest)
            else:dest.unlink(missing_ok=True)
        raise
    return info
