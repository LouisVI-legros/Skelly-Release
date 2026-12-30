from PyQt6.QtWidgets import *
from PyQt6.QtCore import QStandardPaths
from pathlib import Path
import datetime,os,sys,faulthandler,traceback

def colour(n):
    return '#ea5151' if n<=10 else '#ff933c' if n<=25 else '#bad343' if n<=55 else '#38bd83'

from PyQt6.QtCore import QRectF,QVariantAnimation,QEasingCurve
from PyQt6.QtGui import QPainter,QPainterPath,QColor,QLinearGradient
import math

class Liquid(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(10);self.setFixedWidth(134)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.level=self.target=0.
        self.flow=QVariantAnimation(self)
        self.flow.setDuration(1250);self.flow.setStartValue(0.);self.flow.setEndValue(1.)
        self.flow.valueChanged.connect(self.advance)
    def value(self):return self.target
    def setValue(self,n):
        if self.target==n:return
        self.flow.stop();self.origin=self.level;self.target=n;self.flow.start()
    def advance(self,t):
        u=min(1.,t*1.35)
        self.level=self.origin+(self.target-self.origin)*u*u*(3-2*u)
        self.update()
    def hideEvent(self,event):
        self.flow.stop();self.level=self.target
        super().hideEvent(event)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r=QRectF(.5,.5,self.width()-1,self.height()-1)
        path=QPainterPath();path.addRoundedRect(r,4.5,4.5)
        p.fillPath(path,QColor(130,135,150,55));p.setClipPath(path)
        if self.level<=0:return
        x=r.left()+r.width()*self.level/100
        t=self.flow.currentTime()/1250
        amp=min(1.,(r.right()-x)/6,(x-r.left())/6)
        c=QColor(colour(self.level))
        for layer in (1,0):
            wave=QPainterPath();wave.moveTo(-1,-1)
            for i in range(19):
                u=i/18
                dx=amp*(3*layer+2*math.sin(6.283*u+layer+12.566*t)+4*(1-t)*math.sin(6.283*u-18.85*t))
                wave.lineTo(x+dx,u*12-1)
            wave.lineTo(-1,16);wave.closeSubpath()
            g=QLinearGradient(0,0,0,10)
            for a,b in [(0,132),(.32,108),(1,84)]:
                tone=c.lighter(b);tone.setAlpha(96 if layer else 255);g.setColorAt(a,tone)
            p.fillPath(wave,g)

class Meters(QWidget):
    def __init__(self):
        super().__init__()
        l=QGridLayout(self);l.setContentsMargins(0,0,0,0);l.setVerticalSpacing(2);l.setHorizontalSpacing(6);l.setColumnStretch(1,1)
        self.rows=[]
        for i in range(2):
            bar=Liquid()
            row=[QLabel(),bar,QLabel(),QLabel()]
            for j,w in enumerate(row):
                if isinstance(w,QLabel):w.setObjectName("ChatMuted")
                l.addWidget(w,i,j);w.hide()
            self.rows.append(row)
        self.last=None
    def render(self,values):
        if self.last==values:return
        self.last=values
        for i,row in enumerate(self.rows):
            for w in row:w.setVisible(i<len(values))
            if i>=len(values):continue
            label,n,stamp=values[i];a,b,c,d=row
            a.setText(label);c.setText(f'{n:g} %');d.setText(stamp);d.setToolTip('Renouvellement en heure locale')
            b.setValue(n);b.setAccessibleName(label+' · quota restant')
        self.setVisible(bool(values))

def parse(r):
    result=[]
    for field in ('primary','secondary'):
        v=(r.get('rateLimits') or {}).get(field) or {}
        if not isinstance(v.get('usedPercent'),(int,float)):continue
        minutes=v.get('windowDurationMins')
        name={300:'5 h',10080:'Semaine'}.get(minutes,str(minutes)+' min' if minutes else 'Quota')
        date=datetime.datetime.fromtimestamp(v['resetsAt']).strftime('↻ %d/%m à %H:%M') if v.get('resetsAt') else ''
        result.append((name,max(0,min(100,100-v['usedPercent'])),date))
    return result

def launcher(data):
    folder=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    if not folder or Path(folder)==Path.home():return
    def quote(path):return str(path).replace('%','%%').replace('"','\\"')
    text='[Desktop Entry]\nType=Application\nName=Skelly · Discussion\nExec="'+quote(Path.home()/'.local/bin/skelly')+'" --show-chat\nIcon='+str(data/'app/assets/icon.png')+'\nTerminal=false\nCategories=Utility;\n'
    for dest in [data.parent/'applications',Path(folder)]:
        dest.mkdir(exist_ok=True,parents=True)
        p=dest/'skelly-discussion.desktop'
        if not os.path.lexists(p):
            with p.open('x') as out:out.write(text)
            p.chmod(0o755)
def setup(data):
    global log
    try:
        log=open(os.open(data/'plantage.log',os.O_CREAT|os.O_APPEND|os.O_WRONLY,0o600),'a')
        faulthandler.enable(log)
        def record(cls,exc,tb):
            traceback.print_tb(tb,file=log);print(cls.__name__,file=log,flush=True)
        sys.excepthook=record
    except OSError:pass
