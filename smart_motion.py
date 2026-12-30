"""Skelly 2.7: local window-aware placement and R2 sprite player."""
from collections import OrderedDict,defaultdict
import json,math,random,time,os,traceback
from pathlib import Path
from PyQt6.QtCore import QObject,QTimer,Qt,QPoint,QRect,QRectF
from PyQt6.QtGui import QPixmap,QCursor,QPainter
from PyQt6.QtWidgets import QApplication,QMenu,QMessageBox,QInputDialog
from smart_logic import Rect,Obstacle,fit,coverage,risk,best_position,choose_mode,trajectory,candidates,route,placement,placement_needed,moto_eligible
from kwin_bridge import Bridge

CATEGORIES={'marche':'Marche','course':'Course','vol':'Vol','saut':'Saut','levitation':'Lévitation','atterrissage':'Atterrissage','esquive':'Esquive','moto':'Moto'}
TRAVEL_MOTO=('moto-normale','moto-sportive','moto-wheeling','moto-stoppie','moto-drift','moto-demarrage','moto-stationnement')
class SmartMotion(QObject):
    def __init__(self,o,base,data):
        super().__init__(o)
        self.o=o;self.root=Path(base)/'assets';self.bridge=Bridge(self,data)
        self.animations={};self.groups=defaultdict(list);self.cache=OrderedDict()
        self.current=None;self.frame=0;self.mirror=False;self.compact=False;self.manual_until=0;self.next_move=0
        self.last_choice={};self.last_probe=0;self.blocked_moves=0;self.last_requested=None;self.last_actual=None
        self.menu_open=False;self.status='Prêt';self.failed_position=False
        self.decision='Initialisation';self.last_clip='Aucune';self.draw_count=0;self.step_count=0
        self.preview_pending=None;self.preview_requested_at=0;self.last_target=None;self.stalled_since=None
        self.last_manual="Aucun test";self.moto_trips=0;self.eligible_trips=0
        self.force_pending=False;self.user_pause_until=0;self.last_error=''
        self.data=Path(data)
        try:
            manifest=json.loads((self.root/'smart-motion.json').read_text(encoding='utf-8'))
            for a in manifest['animations']:
                if a['category'] not in CATEGORIES or len(a['pose_frames'])!=16 or not (self.root/('smart-'+a['id']+'.png')).is_file():raise ValueError('Ressource invalide')
                self.animations[a['id']]=a;self.groups[a['category']].append(a['id'])
            if len(self.animations)!=43:raise ValueError('Pack incomplet')
        except Exception as e:
            self.animations={};self.groups.clear();self.status='Pack indisponible : '+str(e)
        self.timer=QTimer(self);self.timer.setTimerType(Qt.TimerType.PreciseTimer);self.timer.timeout.connect(self.step)
        self.poller=QTimer(self);self.poller.timeout.connect(self.poll);self.poller.start(1500)
        QTimer.singleShot(500,self.configure)
    def enabled(self):return bool(self.animations) and self.o.settings.get('smart_enabled',True)
    def can_position(self):
        # Native Wayland usually does not let an ordinary Qt client choose positions.
        return not self.failed_position and not QApplication.platformName().startswith('wayland')
    def configure(self):
        if self.enabled() and self.o.isVisible():self.bridge.start()
        else:self.bridge.stop()
    @property
    def moving(self):return self.current is not None
    def screen(self):
        q=QApplication.screenAt(self.o.frameGeometry().center()) or self.o.screen() or QApplication.primaryScreen()
        g=q.availableGeometry();return Rect(g.x(),g.y(),g.width(),g.height())
    def rect(self):return Rect(self.o.x(),self.o.y(),self.o.width(),self.o.height())
    def cursor(self):
        p=QCursor.pos();return p.x(),p.y()
    def blocker(self,manual=False):
        o=self.o
        if not o.isVisible():return 'mascotte masquée'
        if o.drag:return 'déplacement à la souris'
        if not manual and (self.menu_open or QApplication.activeModalWidget() or QApplication.activePopupWidget()):return 'menu ou dialogue modal'
        return ''
    def busy(self):return bool(self.blocker())
    def error(self,where,e):
        self.last_error=f'{where} : {type(e).__name__}: {e}'
        self.status=self.last_error
        try:
            path=self.data/'smart-motion-error.log'
            path.write_text(self.last_error+'\n'+traceback.format_exc(),encoding='utf-8')
        except OSError:pass
    def prepare_motion(self):
        # Interrupt only the existing visual scene; preserve conversation and focus timer.
        o=self.o
        if o.motion.index is not None:o.motion.stop()
        o.life.stop_walk();o.life.bubble.hide()
    def feedback(self,text):
        self.status=text
        try:self.o.life.say(text,ms=3500)
        except Exception:pass
    def restore_size(self):
        if self.compact:
            self.compact=False;self.o.resize_art()
            if self.can_position():
                r=fit(self.rect(),self.screen());self.o.move(r.x,r.y)
    def set_compact(self,on):
        if on==self.compact:return
        self.stop();self.compact=on
        if on:
            h=max(78,min(128,round(int(self.o.settings.get('size',208))*.58)));self.o.setFixedSize(round(h*192/208),h)
        else:self.o.resize_art()
        if self.can_position():
            r=fit(self.rect(),self.screen());self.o.move(r.x,r.y)
        self.o.update()
    def pause(self,seconds=3):
        self.stop();self.manual_until=time.monotonic()+seconds
    def show(self):
        self.o.show();self.o.raise_();self.pause(3);self.restore_size()
    def hide(self):
        self.pause();self.o.life.bubble.hide();self.o.hide()
    def toggle_visible(self):
        if self.o.isVisible():self.hide()
        else:self.show()
    def obstacles(self,screen):
        return [v for v in self.bridge.obs if v.rect.overlap(screen)]
    def poll(self):
        try:self._poll()
        except Exception as e:
            self.stop();self.error('Placement',e);self.manual_until=time.monotonic()+3
    def _poll(self):
        now=time.monotonic()
        if self.preview_pending:return
        if not self.enabled():self.decision='Mode intelligent désactivé';return
        if not self.can_position():self.decision='Positionnement indisponible';return
        if not self.bridge.ready:self.decision='Attente des données KWin';return
        if self.moving:self.decision='Déplacement en cours';return
        blocked=self.blocker()
        if blocked:self.decision=blocked;return
        if now<self.user_pause_until and not self.force_pending:self.decision='Pause manuelle';return
        if now<max(self.manual_until,self.next_move) and not self.force_pending:
            self.decision=f'Attente {math.ceil(max(self.manual_until,self.next_move)-now)} s';return
        force=self.force_pending;self.force_pending=False
        r=self.rect();scr=self.screen();obs=self.obstacles(scr);cursor=self.cursor()
        if not self.compact and not force and not placement_needed(r,scr,obs,cursor):
            self.decision='Zone libre, maintien sur place';return
        h=max(100,min(360,int(self.o.settings.get('size',208))))
        full=Rect(r.x,r.y,round(h*192/208),h)
        full_target=best_position(scr,full,obs,cursor)
        if self.compact and coverage(full_target,obs)<.04 and risk(full_target,obs,cursor)<1:
            self.prepare_motion();self.set_compact(False);r=self.rect()
        target=best_position(scr,r,obs,cursor)
        if self.o.settings.get('smart_compact',True) and coverage(target,obs)>.25 and not self.compact and h>=145:
            self.prepare_motion();self.set_compact(True);r=self.rect()
        target=placement(scr,r,obs,cursor,force)
        self.last_target=target
        if math.hypot(target.x-r.x,target.y-r.y)<20:
            self.decision='Déjà dans la meilleure zone';return
        self.decision=f'Nouvelle place : {target.x}, {target.y}'
        self.travel(target,obs)
    def pick(self,cat,travel=False):
        items=list(self.groups.get(cat,[]))
        if cat=='moto' and travel:items=[x for x in items if x in TRAVEL_MOTO]
        if not items:return None
        choices=[a for a in items if a!=self.last_choice.get(cat)] or items
        aid=random.choice(choices);self.last_choice[cat]=aid;return aid
    def travel(self,target,obs):
        r=self.rect()
        allow=self.o.settings.get('smart_moto',True)
        eligible=allow and moto_eligible(r,target)
        # Alternate eligible trips; never starve motorcycles through random choice.
        cat=choose_mode(r,target,obs,allow_moto=allow,moto_due=self.eligible_trips%2==0)
        started=self.start(self.pick(cat,True),target,False,obs)
        if started and eligible:self.eligible_trips+=1
        if started and cat=='moto':self.moto_trips+=1
        return started
    def roam(self,manual=False):
        if not self.animations:return False
        if not manual and time.monotonic()<max(self.manual_until,self.user_pause_until,self.next_move):return False
        if self.moving or (self.busy() and not manual):return False
        if manual and self.busy():return self.preview(self.pick("marche"))
        if not self.can_position() or not self.bridge.ready:
            if manual:return self.preview(self.pick('marche'))
            return False
        r=self.rect();scr=self.screen();obs=self.obstacles(scr)
        target=best_position(scr,r,obs,self.cursor(),True)
        if math.hypot(target.x-r.x,target.y-r.y)<45:return False
        return self.travel(target,obs)
    def preview(self,aid):
        if not aid or aid not in self.animations:return False
        # QAction is emitted while nested QMenu.exec() is still unwinding.
        self.preview_pending=aid;self.preview_requested_at=time.monotonic()
        self.last_manual=self.status='Test demandé : '+aid
        QTimer.singleShot(0,self.run_preview)
        return True
    def run_preview(self):
        aid=self.preview_pending
        if not aid:return
        # Wait for the menu to unwind, but never let a stale popup block a test forever.
        popup=QApplication.activePopupWidget()
        if popup and popup.isVisible() and time.monotonic()-self.preview_requested_at<.8:
            QTimer.singleShot(100,self.run_preview);return
        self.preview_pending=None
        try:
            o=self.o
            if not o.isVisible():self.show()
            blocked=self.blocker(True)
            if blocked:self.last_manual='Test refusé : '+aid+' · '+blocked;self.feedback(self.last_manual);return
            self.stop();self.prepare_motion()
            self.manual_until=time.monotonic()+4
            r=self.rect();s=self.screen();target=r
            cat=self.animations[aid]['category']
            if self.can_position() and self.bridge.ready and cat not in ('levitation','atterrissage') and aid not in ('moto-burnout',):
                dist=min(330,max(95,s.w//4))
                obs=self.obstacles(s)
                options=[fit(r.at(r.x+dist,r.y),s),fit(r.at(r.x-dist,r.y),s)]
                if cat!='moto':options.append(placement(s,r,obs,self.cursor()))
                options=[p for p in options if math.hypot(p.x-r.x,p.y-r.y)>=25]
                if options:target=min(options,key=lambda p:(risk(p,obs,self.cursor()),-math.hypot(p.x-r.x,p.y-r.y)))
            if not self.start(aid,target,True):
                self.last_manual='Échec : '+aid+' · '+(self.last_error or 'Le test n’a pas démarré');self.feedback(self.last_manual)
        except Exception as e:
            self.stop();self.error('Test manuel',e);self.last_manual='Échec : '+aid+' · '+self.last_error;self.feedback(self.last_error)
    def load(self,aid):
        if aid in self.cache:
            self.cache.move_to_end(aid);return self.cache[aid]
        sheet=QPixmap(str(self.root/('smart-'+aid+'.png')))
        if sheet.isNull() or sheet.width()!=1024 or sheet.height()!=1024:raise ValueError('Atlas invalide : '+aid)
        # Exact alpha bounds were measured offline on the validated R2 PNGs.
        # Avoid platform-specific bitmap-mask conversion during QAction handling.
        parts=[sheet.copy(i%4*256,i//4*256,256,256) for i in range(16)]
        vals=self.animations[aid].get('alpha_bounds',[0,0,256,256])
        union=QRect(*vals)
        if union.isEmpty() or any(p.isNull() for p in parts):raise ValueError('Atlas vide')
        self.cache[aid]=(parts,union)
        # Two decoded atlases at most (~8 MiB + Qt metadata).
        while len(self.cache)>2:self.cache.popitem(last=False)
        return self.cache[aid]
    def start(self,aid,target,manual,obs=None):
        if not aid or aid not in self.animations:return False
        try:self.load(aid)
        except Exception as e:self.error('Chargement atlas',e);return False
        self.stop()
        self.prepare_motion()
        self.start_rect=self.rect();self.end_rect=target;self.area=self.screen()
        self.current=self.animations[aid];self.manual=manual;self.frame=0;self.local_arc=0
        self.points=route(self.start_rect,target,self.area,obs or []) if not manual and self.current['category']!='moto' else [self.start_rect,target]
        self.plan_risk=risk(target,obs or [],None);self.last_plan_check=0
        dx=target.x-self.start_rect.x;self.mirror=dx<0
        distance=sum(math.hypot(b.x-a.x,b.y-a.y) for a,b in zip(self.points,self.points[1:]))
        self.duration=max(1.3,self.current['duration']/1000)
        if not manual:
            speed={'marche':115,'course':260,'vol':420,'moto':460,'esquive':180,'levitation':120,'saut':220,'atterrissage':180}[self.current['category']]
            self.duration=max(.85,min(4.0,max(self.duration*.7,distance/speed)))
        self.started=time.monotonic();self.last_actual=(self.o.x(),self.o.y());self.last_requested=None;self.blocked_moves=0;self.stalled_since=None
        self.last_clip=aid;self.draw_count=0;self.step_count=0;self.last_target=target;self.last_error=''
        self.status='Animation lancée : '+aid
        if manual:self.last_manual=self.status
        self.decision='Test manuel' if manual else 'Déplacement automatique'
        self.timer.start(16 if self.o.settings.get('smart_fps',60)==60 else 33)
        self.o.update();return True
    def step(self):
        try:self._step()
        except Exception as e:self.error('Animation interrompue',e);self.stop()
    def _step(self):
        if not self.moving:return
        o=self.o
        blocked=self.blocker(self.manual)
        if blocked:
            self.status='Animation interrompue : '+blocked;self.stop();return
        self.step_count+=1
        t=min(1,(time.monotonic()-self.started)/self.duration)
        if not self.manual and time.monotonic()-self.last_plan_check>.6:
            self.last_plan_check=time.monotonic()
            if not self.bridge.ready or risk(self.end_rect,self.obstacles(self.area),None)>self.plan_risk+1.6:
                self.status="Destination devenue encombrée";self.stop();self.next_move=time.monotonic()+1.0;return
        r,i=trajectory(self.current['pose_frames'],t,self.start_rect,self.end_rect,self.current['category'],self.area,self.points)
        self.frame=i
        if abs(r.x-o.x())>=2:self.mirror=(r.x<o.x()) != (self.current["style"]=="back")
        if self.can_position() and self.bridge.ready:
            actual=(o.x(),o.y());desired=(r.x,r.y)
            # XWayland can acknowledge geometry asynchronously. Do not treat 15
            # 16-ms ticks as refusal; only flag sustained non-movement.
            if self.last_requested and actual==self.last_actual and math.hypot(desired[0]-actual[0],desired[1]-actual[1])>32:
                if self.stalled_since is None:self.stalled_since=time.monotonic()
                elif time.monotonic()-self.stalled_since>1.5:
                    self.failed_position=True;self.status='Placement bloqué par le système · animation sur place'
            else:self.stalled_since=None
            if desired!=actual and self.can_position():o.move(*desired)
            self.last_actual=actual;self.last_requested=desired
        else:self.local_arc=min(8,max(0,self.start_rect.y-r.y))
        # Give stationary manual previews visible root bobbing even if the
        # compositor refuses movement, without changing validated sprites.
        if self.manual and (self.start_rect==self.end_rect or not self.can_position()):
            self.local_arc=max(self.local_arc,3*abs(math.sin(t*math.pi*5)))
        o.update()
        if t>=1:
            if not self.failed_position:self.status=f'Animation terminée : {self.last_clip} · {self.draw_count} rendus'
            self.stop(completed=True)
    def stop(self,completed=False):
        if not self.moving:return
        if self.manual:
            self.last_manual=f'{"Terminé" if completed else "Interrompu"} : {self.last_clip} · {self.draw_count} rendus'
            self.manual_until=max(self.manual_until,time.monotonic()+3)
        self.timer.stop();self.current=None;self.frame=0;self.next_move=time.monotonic()+2;self.o.update()
    def draw(self,p):
        if not self.moving:return False
        try:return self._draw(p)
        except Exception as e:
            self.error('Rendu',e);self.stop();return False
    def _draw(self,p):
        parts,b=self.cache[self.current['id']]
        x=parts[self.frame]
        w=self.o.width();h=self.o.height()
        scale=min((w-8)/max(1,b.width()),(h-10)/max(1,b.height()))
        # Keep a stable anchor throughout the clip. Root movement belongs to the window.
        p.save()
        try:
            p.translate(w/2,h-4-getattr(self,'local_arc',0))
            if self.mirror:p.scale(-1,1)
            p.drawPixmap(QRectF(-b.center().x()*scale,-(b.bottom()+1)*scale,256*scale,256*scale),x,QRectF(x.rect()))
        finally:p.restore()
        self.draw_count+=1;return True
    def menu(self,m):
        sub=m.addMenu('Déplacements intelligents')
        mode=sub.addAction('Mode intelligent');mode.setCheckable(True);mode.setChecked(self.enabled())
        def set_mode(v):
            self.o.settings['smart_enabled']=v;self.o.save();self.stop()
            if not v:self.restore_size()
            self.configure()
        mode.toggled.connect(set_mode)
        def refresh_mode():
            mode.blockSignals(True);mode.setChecked(self.enabled());mode.blockSignals(False)
        sub.aboutToShow.connect(refresh_mode)
        for key,label,default in [('smart_moto','Autoriser la moto automatiquement',True),('smart_compact','Réduire seulement si écran encombré',True)]:
            a=sub.addAction(label);a.setCheckable(True);a.setChecked(self.o.settings.get(key,default))
            def set_opt(v,k=key):
                self.o.settings[k]=v;self.o.save()
                if k=='smart_compact' and not v:self.restore_size()
            a.toggled.connect(set_opt)
        fps=sub.addMenu('Fluidité')
        for n in (30,60):
            a=fps.addAction(f'{n} FPS (cible)');a.setCheckable(True);a.setChecked(self.o.settings.get('smart_fps',60)==n)
            a.triggered.connect(lambda _,v=n:(self.o.settings.update(smart_fps=v),self.o.save()))
        sub.addAction('Rechercher une place maintenant',self.relocate);sub.addAction('Suspendre 10 minutes',self.suspend)
        sub.addAction('Afficher à taille normale',self.restore_size)
        def test_action(menu,label,aid):
            action=menu.addAction(label)
            action.triggered.connect(lambda checked=False,a=aid:self.preview(a))
        test_action(sub,'Tester la moto maintenant','moto-normale')
        test_action(sub,'Tester un wheeling','moto-wheeling')
        animations=sub.addMenu('Tester les 43 animations')
        for key,label in CATEGORIES.items():
            group=animations.addMenu(label)
            for aid in self.groups.get(key,[]):
                test_action(group,self.animations[aid]['label'],aid)
        sub.addAction('Arrêter le déplacement',lambda:self.stop())
        sub.addAction('Réessayer la connexion KWin',self.reconnect)
        sub.addAction('État et diagnostic',self.diagnostic)
    def reconnect(self):
        self.stop();self.bridge.stop();self.failed_position=False
        QTimer.singleShot(500,self.configure)
    def suspend(self):
        self.stop();self.user_pause_until=time.monotonic()+600
    def relocate(self):
        self.stop();self.user_pause_until=0;self.manual_until=0;self.next_move=0;self.force_pending=True
        QTimer.singleShot(300,self.poll)
    def diagnostic(self):
        r=self.rect();s=self.screen();obs=self.obstacles(s)
        a=next((x.rect for x in obs if x.active and not x.dock),None)
        fmt=lambda q:f'{q.x},{q.y} · {q.w}×{q.h}' if q else '—'
        msg=(f'{len(self.animations)} animations · cible {self.o.settings.get("smart_fps",60)} FPS\n'
             f'{self.bridge.status} · {len(self.bridge.obs)} fenêtres\n'
             f'Réceptions KWin : {getattr(self.bridge,"received",0)}\n'
             f'Qt : {QApplication.platformName()} · mode intelligent : {"ON" if self.enabled() else "OFF"}\n'
             f'Skelly : {fmt(r)} · écran : {fmt(s)}\n'
             f'Fenêtre active : {fmt(a)} · recouvrement : {coverage(r,obs)*100:.0f} %\n'
             f'Décision : {self.decision}\nCible : {fmt(self.last_target)}\n'
             f'Dernière animation : {self.last_clip}\nImages rendues : {self.draw_count} · étapes : {self.step_count}\n'
             f'État : {self.status}\n'
             f'Dernier test manuel : {self.last_manual}\n'
             f'Moto automatique : {"ON" if self.o.settings.get("smart_moto",True) else "OFF"} · {self.moto_trips} trajets lancés / {self.eligible_trips} trajets horizontaux éligibles\n'
             + (f'Erreur : {self.last_error}\n' if self.last_error else '')
             +'Aucun appel à Codex.')
        QMessageBox.information(self.o,'Skelly Smart Motion 2.7.2',msg)
    def close(self):
        self.stop();self.poller.stop();self.bridge.stop()
