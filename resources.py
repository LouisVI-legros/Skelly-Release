"""Read-only process and system stats from Linux procfs."""
import os,time
from pathlib import Path
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QDialog,QVBoxLayout,QLabel,QPushButton
from PyQt6.QtCore import Qt

def processes(root):
    records={}
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():continue
        try:
            raw=(path/"stat").read_text()
            rest=raw[raw.rfind(")")+2:].split()
            records[int(path.name)]=(int(rest[1]),int(rest[11])+int(rest[12]),int(rest[19]),max(0,int(rest[21])))
        except (OSError,ValueError,IndexError):continue
    ids={root}
    while True:
        found=ids|{pid for pid,r in records.items() if r[0] in ids}
        if found==ids:break
        ids=found
    return {(pid,records[pid][2]):(records[pid][1],records[pid][3]) for pid in ids if pid in records}

def memory_pc():
    try:
        mem={line.split(":")[0]:int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if ":" in line}
        return mem.get("MemTotal",0)*1024,mem.get("MemAvailable",0)*1024
    except (OSError,ValueError,IndexError):return 0,0

class ResourceDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent,Qt.WindowType.Window);self.setWindowTitle("Ressources de Skelly");self.resize(390,260)
        layout=QVBoxLayout(self)
        self.label=QLabel("Mesure en cours…");self.label.setWordWrap(True);layout.addWidget(self.label)
        note=QLabel("CPU : 100 % correspond à un cœur logique. La RAM RSS des sous-processus est indicative (certaines pages peuvent être partagées).");note.setWordWrap(True);layout.addWidget(note)
        close=QPushButton("Fermer");close.clicked.connect(self.accept);layout.addWidget(close)
        self.prev=processes(os.getpid());self.last=time.monotonic()
        self.timer=QTimer(self);self.timer.timeout.connect(self.sample);self.timer.start(1000)
        self.finished.connect(lambda _:self.timer.stop());self.sample()
    def sample(self):
        current=processes(os.getpid());now=time.monotonic();elapsed=now-self.last
        ticks=os.sysconf("SC_CLK_TCK");page=os.sysconf("SC_PAGE_SIZE")
        cpu=sum(max(0,v[0]-self.prev[k][0]) for k,v in current.items() if k in self.prev)/(ticks*elapsed)*100 if elapsed>=.2 else 0
        own=sum(v[1]*page for k,v in current.items() if k[0]==os.getpid())
        child=sum(v[1]*page for k,v in current.items() if k[0]!=os.getpid())
        total,available=memory_pc()
        self.label.setText(f"Skelly — processeur : {cpu:.1f} %\n\nInterface : {own/1048576:.1f} Mo de RAM\nSous-processus (Codex, Whisper…) : {child/1048576:.1f} Mo\nTotal résident indicatif : {(own+child)/1048576:.1f} Mo\n\nRAM disponible sur le PC : {available/1073741824:.1f} / {total/1073741824:.1f} Go")
        self.prev=current;self.last=now
