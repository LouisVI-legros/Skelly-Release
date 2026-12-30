from PyQt6.QtCore import *
from PyQt6.QtGui import *
from PyQt6.QtWidgets import QApplication
import math,random,time,datetime,shutil,json
from pathlib import Path
LABELS=['Assise sur la barre','Accrochée au curseur','Attraper la souris','Se cacher','Téléphone','Café','Bâiller','Ordinateur','Parapluie','Frissonner','Danser','Applaudir','Sur le chat','Entrer par le bord']
class Stage:
    def __init__(self,o,base):
        self.o=o;self.seq=[];self.index=None;self.last=None
        self.sheet=QPixmap(str(base/'assets/motion.png'))
        self.pics=[]
        for i in range(12):
            pic=self.sheet.copy(i%4*313,i//4*313,313,313)
            region=QRegion(pic.mask()).boundingRect()
            self.pics.append(pic.copy(region))
        self.timer=QTimer(o);self.timer.setTimerType(Qt.TimerType.PreciseTimer);self.timer.timeout.connect(self.step)
        self.idle=QTimer(o);self.idle.timeout.connect(self.poll);self.idle.start(30000)
        self.next=time.monotonic()+120;self.music=False;self.last_scene=0
    def typing(self):
        o=self.o
        if o.dialog and o.dialog.isVisible() and o.input.toPlainText() and o.life.free() and self.index is None and o.settings.get('gaze',True):
            delta=o.dialog.mapToGlobal(o.input.geometry().center())-o.geometry().center()
            a=round((math.degrees(math.atan2(delta.x(),-delta.y()))%360)/22.5)%16
            o.row=9+a//8;o.frame=a%8;o.anim.start(850);o.update()
    def menu(self,m):
        sub=m.addMenu('Nouvelles scènes')
        for i,name in enumerate(LABELS):sub.addAction(name,lambda _,k=i:self.play(k))
        sub.addAction('Arrêter',self.stop)
        for key,label in [('scenes','Activités spontanées'),('music','Danser avec le lecteur MPRIS')]:
            a=m.addAction(label);a.setCheckable(True);a.setChecked(self.o.settings.get(key,key=='scenes'))
            a.toggled.connect(lambda v,k=key:(self.o.settings.update({k:v}),self.o.save()))
    def poll(self):
        o=self.o;t=time.monotonic()
        if not o.life.free() or self.index!=None:return
        if o.settings.get('music') and shutil.which('playerctl'):
            p=QProcess(o)
            def music(*args):
                playing=bytes(p.readAllStandardOutput()).strip()==b'Playing'
                if playing and not self.music:self.play(10)
                self.music=playing;p.deleteLater()
            p.finished.connect(music);p.start('playerctl',['status'])
        if o.settings.get('scenes',True) and shutil.which('wmctrl') and t>getattr(self,'wincheck',0):
            self.wincheck=t+300
            q=QProcess(o)
            def windows(*_):
                if len(bytes(q.readAllStandardOutput()).splitlines())>=12 and o.life.free():o.life.play('tease',True,True);o.life.say("Tu comptes les fermer un jour, toutes ces fenêtres ?")
                q.deleteLater()
            q.finished.connect(windows);q.start('wmctrl',['-l'])
        if t>=self.next and o.settings.get('scenes',True):
            self.next=t+random.randint(240,480);h=datetime.datetime.now().hour
            self.play(random.choice([4,7,5 if h<12 else 6] if getattr(o,"smart",None) and o.smart.enabled() else [4,7,5 if h<12 else 6 if h>20 else 0,13]))
    def start(self):
        self.begin=time.monotonic();self.frame=0;self.timer.start(16);self.o.update()
    def stop(self):
        if self.index is not None:self.o.move(self.home)
        self.timer.stop();self.index=None;self.seq=[];self.o.update()
    def play(self,i):
        o=self.o
        if not o.life.active():return
        self.stop();o.life.reset();self.home=o.pos();self.index=i;self.duration=7;self.fall=None
        if i in (3,12):o.show_chat()
        self.start()
    def step(self):
        t=time.monotonic()-self.begin;o=self.o;i=self.index
        self.frame=max(self.frame+1,int(t*60))
        self.timer.setInterval(max(1,round(1000*((self.frame+1)/60-t))) if self.frame/60>=t-.01 else 17)
        if t>=self.duration or (i!=None and (o.busy or o.drag)) or i is None:self.stop();return
        r=o.screen().availableGeometry();w=o.width();h=o.height()
        def move(x,y):o.move(max(r.left(),min(r.right()-w,int(x))),max(r.top(),min(r.bottom()-h,int(y))))
        if i==0:move(o.x(),r.bottom()-h)
        if i in (1,2):
            c=QCursor.pos();target=c-QPoint(w//2,8 if i==1 else h//2)
            v=o.pos()+(target-o.pos())*(1 if i==1 else .043)
            move(v.x(),v.y())
        if i==13:move(r.right()-w+(self.home.x()-r.right()+w)*min(1,t/1.2),self.home.y())
        if i in (3,12):
            if o.dialog.isVisible() and self.fall is None:
                g=o.dialog.frameGeometry()
                if i==3:move(g.left()-w*.71,g.center().y()-h/2)
                else:move(g.left()+max(0,g.width()-w)*(.5-.5*math.cos(t)),g.top()-h)
            else:
                if self.fall is None:self.fall=(t,o.y())
                move(o.x(),self.fall[1]+900*(t-self.fall[0])**2)
        o.update()
    def draw(self,p):
        t=time.monotonic()-getattr(self,'begin',0);o=self.o
        i=self.index
        if i is None:return False
        if i in (12,13) and (i==12 or t<1.2):x=o.sheet.copy((int(t*9)%8)*192,208,192,208)
        else:x=self.pics[i if i<12 else 0]
        s=min((o.height()-10)/x.height(),(o.width()-6)/x.width());w=x.width()*s;h=x.height()*s
        wave=math.sin(t*(15 if i in (9,11) else 7 if i==10 else 2.8))
        p.save();p.translate(o.width()/2,o.height()-5-abs(wave)*(13 if i==10 else 2));p.rotate(wave*(8 if i==10 else 3 if i in (9,11) else .9))
        p.drawPixmap(QRect(round(-w/2),-round(h),round(w),round(h)),x);p.restore();return True
