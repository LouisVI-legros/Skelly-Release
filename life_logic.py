"""Pure local helpers for Skelly's desktop life."""
from pathlib import Path
from datetime import datetime
import random

def cpu_sample(path=Path("/proc/stat")):
    try:
        values=list(map(int,path.read_text().splitlines()[0].split()[1:9]))
        return sum(values),values[3]+values[4]
    except (OSError,ValueError,IndexError):
        return None

def cpu_percent(previous,current):
    if not previous or not current:return None
    total=current[0]-previous[0]
    idle=current[1]-previous[1]
    return max(0,min(100,100*(total-idle)/total)) if total>0 and idle>=0 else None

def battery_state(root=Path("/sys/class/power_supply")):
    states=[]
    try: paths=list(root.iterdir())
    except OSError:return None
    for p in paths:
        try:
            if (p/"type").read_text().strip()!="Battery":continue
            if (p/"present").exists() and (p/"present").read_text().strip()=="0":continue
            level=int((p/"capacity").read_text().strip())
            status=(p/"status").read_text().strip()
            states.append((level,status))
        except (OSError,ValueError):continue
    if not states:return None
    return min(states,key=lambda x:x[0])

def rps_result(user,other):
    if user==other:return "Égalité !"
    if (user,other) in {("Pierre","Ciseaux"),("Feuille","Pierre"),("Ciseaux","Feuille")}:
        return "Tu gagnes !"
    return "Skelly gagne !"

def parse_time(value):
    if len(value)!=5 or value[2]!=":":raise ValueError("Format HH:MM attendu.")
    return datetime.strptime(value,"%H:%M").strftime("%H:%M")

def due_reminders(items,now,seen):
    keydate=now.date().isoformat()
    result=[]
    for item in items:
        key=keydate+"/"+str(item.get("id",""))
        if item.get("time")==now.strftime("%H:%M") and key not in seen:
            result.append((key,item.get("text","")))
    return result

QUIZ=[
 ("Quel bureau est disponible sur Fedora ?",["KDE Plasma","Finder","Explorer"],0),
 ("Quel protocole d'affichage est courant sur Linux ?",["Wayland","VGA","FTP"],0),
 ("Quel animal est représenté par un Tux ?",["Un pingouin","Un renard","Un manchot"],2),
 ("Quelle commande affiche l'utilisation de la mémoire sous Linux ?",["ls","free -h","pwd"],1),
]
