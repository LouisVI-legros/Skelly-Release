"""Local chat archive management; never calls a model."""
from pathlib import Path
from datetime import datetime
import uuid
from vault import atomic_json,read_json

def now():return datetime.now().astimezone().isoformat(timespec="seconds")
def title_for(record):
    if record.get("title"):return str(record["title"])
    for message in record.get("messages",[]):
        if message.get("role")=="user" and str(message.get("text","")).strip():
            text=" ".join(str(message["text"]).split())
            return text[:64]+("…" if len(text)>64 else "")
    return "Nouvelle conversation"

def blank():return {"thread":None,"messages":[],"id":uuid.uuid4().hex,"created":now(),"updated":now()}

def normalized(record,fallback=None):
    if not isinstance(record,dict) or not isinstance(record.get("messages"),list):return None
    r=dict(record)
    r.setdefault("id",uuid.uuid4().hex)
    r.setdefault("created",fallback or now());r.setdefault("updated",r["created"])
    return r

class HistoryStore:
    def __init__(self,data):
        self.data=Path(data);self.current=self.data/"conversation.json";self.archive_dir=self.data/"history"
        self.archive_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
    def read(self,path):
        path=Path(path)
        try:fallback=datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds")
        except OSError:return None
        return normalized(read_json(path,None),fallback)
    def active(self):return self.read(self.current) or blank()
    def save(self,record):atomic_json(self.current,record)
    def archives(self,query=""):
        query=query.strip().casefold();result=[]
        for path in self.archive_dir.glob("*.json"):
            r=self.read(path)
            if r is None:continue
            if query and query not in title_for(r).casefold() and not any(query in str(m.get("text","")).casefold() for m in r["messages"]):continue
            result.append((path,r))
        return sorted(result,key=lambda item:item[1].get("updated",""),reverse=True)
    def archive(self,record):
        if not record.get("messages"):return
        path=self.archive_dir/(str(uuid.uuid4().hex)+".json")
        atomic_json(path,record)
    def switch(self,record,path):
        path=Path(path)
        if path.parent.resolve()!=self.archive_dir.resolve() or path.suffix!=".json":raise ValueError("Archive invalide.")
        next_record=self.read(path)
        if next_record is None:raise ValueError("Conversation illisible.")
        self.archive(record);self.save(next_record)
        try:path.unlink()
        except OSError:pass # Preserve both copies rather than lose the active record.
        return next_record
    def new(self,record):
        self.archive(record)
        r=blank();self.save(r);return r
    def rename(self,path,title):
        path=Path(path)
        if path.parent.resolve()!=self.archive_dir.resolve():raise ValueError("Archive invalide.")
        r=self.read(path)
        if r is None:raise ValueError("Conversation illisible.")
        r["title"]=title.strip();atomic_json(path,r)
    def remove(self,path):
        path=Path(path)
        if path.parent.resolve()!=self.archive_dir.resolve() or path.suffix!=".json":raise ValueError("Archive invalide.")
        path.unlink()
