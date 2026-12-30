"""Skelly's local behaviours. No model or internet calls."""
from pathlib import Path
from collections import deque
from datetime import datetime,timedelta
from time import monotonic
from math import sin
import random, uuid, shutil
from PyQt6.QtCore import QObject, QTimer, Qt, QRect, QProcess
from PyQt6.QtGui import QPixmap,QCursor
from PyQt6.QtWidgets import (QApplication,QWidget,QLabel,QMenu,QDialog,QVBoxLayout,
    QHBoxLayout,QCheckBox,QSpinBox,QPushButton,QInputDialog,QMessageBox)
from life_logic import cpu_sample,cpu_percent,battery_state,rps_result,parse_time,due_reminders,QUIZ

# Grid rectangles supplied by the generated atlas; replaced with measured bounds when packaged.
BOUNDS=[(i%4*320,i//4*320,320,320) for i in range(11)]
MAX_W=320
MAX_H=320
POSES={
 "sleep":(1,"Bonne nuit…",0),
 "battery":(2,"Branche le chargeur, je vais disparaître !",7),
 "hot":(3,"Il chauffe, ton PC là…",6),
 "tea":(4,"Petite pause thé.",12),
 "happy":(5,"C'est carré !",4),
 "tired":(6,"Je commence à fatiguer, moi.",8),
 "sulk":(7,"Bon, d'accord…",7),
 "tease":(8,"Tu fais encore quoi là ? 😏",6),
 "annoyed":(9,"Eh, doucement avec la souris !",5),
 "read":(10,"On se concentre.",0),
}
LABELS={"sleep":"Dormir (coussin)","battery":"Panique batterie","hot":"Coup de chaud","tea":"Pause thé / café","happy":"Joyeuse","tired":"Fatiguée","sulk":"Boudeuse","tease":"Taquine","annoyed":"Agacée","read":"Lire un livre"}
DEFAULTS={"sleep":True,"walk":True,"battery":True,"cpu":True,"bubbles":True,"moods":True,"touch":True,"greet":True}
LINES=["Alors, on avance ?","Tu n'as pas encore changé de distribution, j'espère.","Petite pause, ça fait du bien.","Je te vois venir. 😏","Allez, courage.","T'as ouvert combien d'onglets là ?","Eh, t'es concentré ou tu fais semblant ?"]

class Life(QObject):
    def __init__(self,owner,base):
        super().__init__(owner)
        self.o=owner
        self.sheet=QPixmap(str(base/"assets/life.png"))
        self.frames=[self.sheet.copy(*b) for b in BOUNDS] if not self.sheet.isNull() else []
        self.pose=None; self.pose_until=0; self.pose_start=0; self.auto_sleep=False
        self.last_activity=monotonic(); self.last_pointer=QCursor.pos()
        self.clicks=deque(); self.click_next=0
        self.walk_target=None; self.walk_steps=0; self.last_cpu=cpu_sample(); self.cpu_streak=0; self.cpu_next=0
        self.battery_done=False; self.next_walk=monotonic()+random.randint(240,480)
        self.next_bubble=monotonic()+random.randint(600,1200); self.next_mood=monotonic()+random.randint(180,420)
        self.focus_until=0
        self.pulse=QTimer(self); self.pulse.timeout.connect(self.animate); self.pulse.start(80)
        self.walk_timer=QTimer(self); self.walk_timer.timeout.connect(self.walk_step)
        self.clock=QTimer(self); self.clock.timeout.connect(self.poll); self.clock.start(5000)
        self.idle_probe=QProcess(self); self.idle_probe.finished.connect(self.idle_result)
        self.idle_next=0; self.idle_report=None; self.idle_stamp=0
        self.bubble=QLabel(None,Qt.WindowType.FramelessWindowHint|Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowDoesNotAcceptFocus)
        self.bubble.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating); self.bubble.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.bubble.setTextFormat(Qt.TextFormat.PlainText); self.bubble.setWordWrap(True); self.bubble.setMaximumWidth(260)
        self.bubble.setStyleSheet("QLabel {background:#292c35;color:#ffffff;border:1px solid #6c7080;border-radius:12px;padding:10px;font-size:12px;}")
        self.bubble_timer=QTimer(self); self.bubble_timer.setSingleShot(True); self.bubble_timer.timeout.connect(self.bubble.hide)
        QTimer.singleShot(900,self.greet)
    def config(self):
        value=self.o.settings.get("life_options",{})
        return {**DEFAULTS,**(value if isinstance(value,dict) else {})}
    def enabled(self,key):
        return self.config().get(key,True)
    def active(self):
        return bool(self.frames) and not (getattr(self.o,"smart",None) and self.o.smart.moving) and self.o.isVisible() and not self.o.busy and not self.o.drag
    def free(self):
        return self.active() and not self.pose and self.walk_target is None and not self.focus_until and self.o.once is None
    def activity(self):
        self.last_activity=monotonic()
        if self.pose=="sleep" and self.auto_sleep:self.clear()
    def pointer(self,pos):
        if pos==self.last_pointer:return
        self.last_pointer=pos; self.activity()
    def tap(self):
        self.activity()
        if self.pose=="sleep":self.clear()
        self.stop_walk()
        if not self.active() or not self.enabled("touch"):return False
        now=monotonic();self.clicks.append(now)
        while self.clicks and now-self.clicks[0]>2.8:self.clicks.popleft()
        if len(self.clicks)>=4 and now>=self.click_next:
            self.clicks.clear();self.click_next=now+15;self.play("annoyed")
            return True
        return False
    def say(self,text,ms=5500):
        if not self.o.isVisible():return
        self.bubble.setText(str(text));self.bubble.adjustSize()
        self.reposition_bubble()
        self.bubble.show();self.bubble_timer.start(ms)
    def reposition_bubble(self):
        screen=QApplication.screenAt(self.o.mapToGlobal(self.o.rect().center())) or QApplication.primaryScreen()
        r=screen.availableGeometry()
        x=self.o.x()+(self.o.width()-self.bubble.width())//2
        y=self.o.y()-self.bubble.height()-5
        if y<r.top():y=self.o.y()+self.o.height()+5
        self.bubble.move(max(r.left(),min(x,r.right()-self.bubble.width()+1)),max(r.top(),min(y,r.bottom()-self.bubble.height()+1)))
    def greet(self):
        if self.enabled("greet") and self.free():
            self.o.mode(3,True);self.say("Hello!")
    def clear(self):
        self.pose=None;self.pose_until=0;self.auto_sleep=False;self.o.update()
    def play(self,key,automatic=False,quiet=False):
        if key not in POSES or not self.active():return False
        self.stop_walk()
        idx,text,duration=POSES[key]
        self.pose=key;self.pose_start=monotonic();self.pose_until=self.pose_start+duration if duration else 0
        self.auto_sleep=automatic and key=="sleep"
        if not quiet:self.say(text)
        self.o.update();return True
    def paint(self,painter):
        if not self.pose or not self.frames or self.o.busy:return False
        idx=POSES[self.pose][0]
        if idx>=len(self.frames):return False
        pic=self.frames[idx]
        scale=min((self.o.width()-8)/MAX_W,(self.o.height()-8)/MAX_H)
        w=max(1,round(pic.width()*scale));h=max(1,round(pic.height()*scale))
        t=monotonic()-self.pose_start
        wobble=sin(t*16)*2.5 if self.pose in ("battery","hot","annoyed") else sin(t*2.7)*0.8
        bob=round(abs(sin(t*4))*3) if self.pose =="happy" else round(sin(t*2)*1)
        painter.save();painter.translate(self.o.width()/2,self.o.height()-4+bob)
        painter.rotate(wobble)
        painter.drawPixmap(QRect(-w//2,-h,w,h),pic);painter.restore()
        return True
    def animate(self):
        now=monotonic()
        if self.pose and self.pose_until and now>=self.pose_until:self.clear()
        if self.o.busy:
            if self.walk_target is not None:self.stop_walk()
            if self.bubble.isVisible():self.bubble.hide()
            if self.pose and self.pose not in ("read","sleep"):self.clear()
        if not self.o.isVisible():
            if self.bubble.isVisible():self.bubble.hide()
            if self.walk_target is not None:self.stop_walk()
        elif self.bubble.isVisible():self.reposition_bubble()
        if self.pose and self.o.isVisible():self.o.update()
    def start_walk(self,manual=False):
        if getattr(self.o,"smart",None) and self.o.smart.enabled():return self.o.smart.roam(manual)
        if not self.active() or self.focus_until:return False
        self.clear()
        screen=QApplication.screenAt(self.o.mapToGlobal(self.o.rect().center())) or QApplication.primaryScreen()
        r=screen.availableGeometry()
        x=self.o.x();distance=random.randint(70,170)
        targets=[v for v in (x-distance,x+distance) if r.left()<=v<=r.right()-self.o.width()+1]
        if not targets:return False
        self.walk_target=random.choice(targets);self.o.mode(1 if self.walk_target>x else 2);self.walk_timer.setTimerType(Qt.TimerType.PreciseTimer);self.walk_timer.start(17)
        return True
    def walk_step(self):
        if self.walk_target is None or not self.active():self.stop_walk();return
        x=self.o.x();diff=self.walk_target-x
        if abs(diff)<=4:self.o.move(self.walk_target,self.o.y());self.stop_walk();return
        self.o.move(x+(2 if diff>0 else -2),self.o.y())
        # Native Wayland can forbid positioning. Stop after a bounded number of steps.
        self.walk_steps=getattr(self,"walk_steps",0)+1
        if self.walk_steps>100:self.stop_walk()
    def stop_walk(self):
        was=self.walk_target is not None
        self.walk_target=None;self.walk_timer.stop();self.walk_steps=0
        if was:self.o.mode(7 if self.o.busy else 0)
    def idle_result(self,*_):
        try:
            val=bytes(self.idle_probe.readAllStandardOutput()).decode().strip().split()
            self.idle_probe.readAllStandardError()
            if val and val[0] in ("u","t","x"):
                self.idle_report=int(val[-1]);self.idle_stamp=monotonic()
        except (ValueError,IndexError):pass
    def poll_idle(self,now):
        if now>=self.idle_next:
            self.idle_next=now+30
            if shutil.which("busctl") and self.idle_probe.state()==QProcess.ProcessState.NotRunning:
                self.idle_probe.start("busctl",["--user","--timeout=1s","call","org.freedesktop.ScreenSaver","/ScreenSaver","org.freedesktop.ScreenSaver","GetSessionIdleTime"])
        if self.idle_report is not None and now-self.idle_stamp<45:
            return min(now-self.last_activity,self.idle_report+now-self.idle_stamp)
        return now-self.last_activity
    def poll(self):
        now=monotonic()
        idle=self.poll_idle(now)
        if self.auto_sleep and idle<30:self.clear()
        if self.focus_until and now>=self.focus_until:
            self.focus_until=0
            if self.pose=="read":self.clear()
            self.say("Session de concentration terminée.",8000)
        self.reminder_check()
        if not self.active():return
        battery=battery_state()
        if battery:
            level,state=battery
            if getattr(self,"previous_state",None)=="Discharging" and state=="Charging":self.say("Ah, enfin le chargeur !")
            self.previous_state=state
            if level>=15 or state!="Discharging":self.battery_done=False
            if self.enabled("battery") and state=="Discharging" and level<=10 and not self.battery_done:
                self.battery_done=True;self.play("battery",True);return
        curr=cpu_sample();percent=cpu_percent(self.last_cpu,curr);self.last_cpu=curr
        self.cpu_streak=self.cpu_streak+1 if percent is not None and percent>=90 else 0
        if self.enabled("cpu") and self.cpu_streak>=3 and now>=self.cpu_next:
            self.cpu_next=now+300;self.play("hot",True);return
        if self.focus_until:
            if not self.pose:self.play("read",True,True)
            return
        if self.enabled("sleep") and idle>=self.o.settings.get("life_idle_minutes",5)*60 and not self.pose and self.walk_target is None:
            self.play("sleep",True,True);return
        if not self.free() or self.bubble.isVisible():return
        if self.enabled("walk") and now>=self.next_walk:
            self.next_walk=now+random.randint(240,480);self.start_walk();return
        if self.enabled("moods") and now>=self.next_mood:
            self.next_mood=now+random.randint(180,420);self.play(random.choice(["tea","happy","tired","sulk","tease"]),True);return
        if self.enabled("bubbles") and now>=self.next_bubble:
            self.next_bubble=now+random.randint(600,1200);self.say(random.choice(LINES))
    def focus(self):
        n,ok=QInputDialog.getInt(self.o,"Concentration","Durée en minutes",25,1,180)
        if ok:
            self.focus_until=monotonic()+n*60;self.play("read",quiet=True);self.say(f"C'est parti pour {n} min de concentration.")
    def reminder_check(self):
        now=datetime.now().astimezone();items=self.o.settings.get("life_reminders",[])
        seen=self.o.settings.get("life_reminder_seen",[])
        if not self.o.isVisible():return
        due=due_reminders(items,now,seen)
        if due:
            prefix=now.date().isoformat()+"/"
            self.o.settings["life_reminder_seen"]=[s for s in seen if s.startswith(prefix)]+[k for k,_ in due]
            self.o.save();self.say("\n".join(text for _,text in due),10000)
    def add_reminder(self):
        when,ok=QInputDialog.getText(self.o,"Rappel quotidien","Heure au format HH:MM")
        if not ok:return
        try:when=parse_time(when)
        except ValueError:QMessageBox.warning(self.o,"Heure invalide","Exemple : 18:30");return
        text,ok=QInputDialog.getText(self.o,"Rappel quotidien","Message à afficher")
        if ok and text.strip():
            items=list(self.o.settings.get("life_reminders",[]));items.append({"time":when,"text":text.strip(),"id":uuid.uuid4().hex})
            self.o.settings["life_reminders"]=items;self.o.save();self.say("Rappel enregistré.")
    def remove_reminder(self):
        items=self.o.settings.get("life_reminders",[])
        if not items:QMessageBox.information(self.o,"Rappels","Aucun rappel enregistré.");return
        options=[f"{i+1}. {v['time']} — {v['text']}" for i,v in enumerate(items)]
        value,ok=QInputDialog.getItem(self.o,"Rappels","Choisis le rappel à retirer",options,0,False)
        if ok:
            items=list(items);items.pop(options.index(value));self.o.settings["life_reminders"]=items;self.o.save()
    def rps(self):
        choices=["Pierre","Feuille","Ciseaux"]
        choice,ok=QInputDialog.getItem(self.o,"Pierre-feuille-ciseaux","Tu joues quoi ?",choices,0,False)
        if ok:
            other=random.choice(choices);result=rps_result(choice,other)
            self.play("tease" if result=="Skelly gagne !" else "happy",quiet=True)
            QMessageBox.information(self.o,"Pierre-feuille-ciseaux",f"Toi : {choice}\nSkelly : {other}\n\n{result}")
    def coin(self):
        self.say(random.choice(["Pile !","Face !"]));self.play("happy",quiet=True)
    def quiz(self):
        questions=random.sample(QUIZ,len(QUIZ));score=0;played=0
        for question,answers,correct in questions:
            choice,ok=QInputDialog.getItem(self.o,"Quiz de Skelly",question,answers,0,False)
            if not ok:break
            played+=1;good=choice==answers[correct];score+=int(good)
            QMessageBox.information(self.o,"Quiz de Skelly","Bien joué !" if good else "La réponse : "+answers[correct])
        if played:QMessageBox.information(self.o,"Quiz de Skelly",f"Score : {score}/{played}")
    def settings(self):
        d=QDialog(self.o,Qt.WindowType.Window);d.setWindowTitle("Vie de Skelly");layout=QVBoxLayout(d)
        checks={};current=self.config()
        for key,label in [("greet","Saluer au démarrage"),("sleep","Dormir quand le PC est inactif"),("walk","Promenades spontanées"),("battery","Réagir à la batterie faible"),("cpu","Réagir au processeur chargé"),("bubbles","Petites remarques spontanées"),("moods","Humeurs et pauses spontanées"),("touch","Clics répétés")]:
            cb=QCheckBox(label);cb.setChecked(current[key]);layout.addWidget(cb);checks[key]=cb
        layout.addWidget(QLabel("Inactivité avant sommeil (minutes)"))
        idle=QSpinBox();idle.setRange(1,60);idle.setValue(self.o.settings.get("life_idle_minutes",5));layout.addWidget(idle)
        hint=QLabel("Le suivi de la souris dépend de KDE/Wayland. Aucune interaction n'est envoyée à Codex.");hint.setWordWrap(True);layout.addWidget(hint)
        save=QPushButton("Enregistrer");layout.addWidget(save)
        def apply():
            self.o.settings["life_options"]={k:cb.isChecked() for k,cb in checks.items()}
            self.o.settings["life_idle_minutes"]=idle.value();self.o.save()
            if not checks["sleep"].isChecked() and self.auto_sleep:self.clear()
            d.accept()
        save.clicked.connect(apply);d.exec()
    def menu(self,menu):
        life=menu.addMenu("Vie de Skelly")
        self.o.motion.menu(life)
        anim=life.addMenu("Animations et accessoires")
        for row,name in [(3,"Saluer"),(4,"Sauter")]:anim.addAction(name,lambda _,r=row:(self.reset(),self.o.mode(r,True)))
        for key,label in LABELS.items():
            anim.addAction(label,lambda checked=False,k=key:self.play(k))
        anim.addAction("Se promener",lambda:self.start_walk(True));anim.addAction("Revenir à la normale",self.reset)
        games=life.addMenu("Mini-jeux");games.addAction("Pierre-feuille-ciseaux",self.rps);games.addAction("Pile ou face",self.coin);games.addAction("Quiz",self.quiz)
        tools=life.addMenu("Activités");tools.addAction("Concentration",self.focus)
        rem=tools.addMenu("Rappels quotidiens");rem.addAction("Ajouter un rappel",self.add_reminder);rem.addAction("Supprimer un rappel",self.remove_reminder)
        life.addAction("Réglages de vie",self.settings)
    def reset(self):
        self.focus_until=0;self.stop_walk();self.clear();self.bubble.hide()
    def close(self):
        self.clock.stop();self.pulse.stop();self.walk_timer.stop();self.bubble.close()
        if self.idle_probe.state()!=QProcess.ProcessState.NotRunning:self.idle_probe.kill()
