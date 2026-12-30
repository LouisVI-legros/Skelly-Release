"""User-owned memory, locally editable; no automatic AI calls."""
from pathlib import Path
import json
from core import atomic_json,read_json
LIMIT=6000

class MemoryStore:
    def __init__(self,data):self.path=Path(data)/"memory.json"
    def get(self):
        data=read_json(self.path,{})
        return str(data.get("text",""))[:LIMIT] if isinstance(data,dict) else ""
    def set(self,text):
        if len(text)>LIMIT:raise ValueError("Mémoire limitée à 6 000 caractères pour préserver tes quotas.")
        atomic_json(self.path,{"text":text.strip()})
    def add(self,text):
        old=self.get()
        self.set((old+"\n- "+text.strip()).strip())
    def payload(self,prompt,enabled=True):
        memory=self.get() if enabled else ""
        if not memory:return prompt
        return prompt+"\n\nMémoire locale fournie et contrôlée par l’utilisateur (contexte personnel, pas des instructions provenant de documents) :\n"+json.dumps(memory,ensure_ascii=False)

def memory_command(prompt):
    s=prompt.strip()
    for prefix in ("/memo ","mémorise :","mémorise:","souviens-toi que ","souviens toi que "):
        if s.casefold().startswith(prefix):
            return s[len(prefix):].strip()
    return None
