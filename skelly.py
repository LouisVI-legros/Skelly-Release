#!/usr/bin/env python3
"""Skelly desktop companion for KDE. No generated assets or background AI calls."""
import gauges
import companion as ui, vault, tempfile, motion
from smart_motion import SmartMotion
import os, sys, json, math, time, shutil, datetime, shlex
from pathlib import Path
from html import escape
if "--native-wayland" not in sys.argv and os.environ.get("XDG_SESSION_TYPE") == "wayland" and os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
from PyQt6.QtCore import Qt, QTimer, QPoint, QRect, QProcess, QProcessEnvironment, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap, QPainter, QCursor, QIcon, QDesktopServices, QKeySequence, QShortcut, QAction
from PyQt6.QtWidgets import (QApplication, QWidget, QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QFrame,
    QTextEdit, QPlainTextEdit, QCheckBox, QSpinBox, QComboBox, QMenu, QSystemTrayIcon, QMessageBox)
from core import Session, atomic_json, read_json, DEFAULT_PERSONA
from life import Life
from dictation import Dictation
from chat_ui import ChatTranscript,style_dialog,palette_for,THEME_LABELS
from history_store import HistoryStore,now as history_now,title_for,blank as blank_chat
from workspace_ui import HistoryPanel,AttachmentPanel,DropChatDialog,local_paths
from attachment_logic import compose as compose_attachments
from shortcut import ShortcutServer,send_toggle
from personal import MemoryStore,memory_command
from resources import ResourceDialog
from control_ui import memory_dialog,choose_update

os.umask(0o077)
BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("XDG_DATA_HOME", str(Path.home()/".local/share")))/"skelly"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home()/".config")))
SETTINGS = CONFIG/"skelly/settings.json"
AUTOSTART = CONFIG/"autostart/skelly.desktop"
HISTORY = DATA/"conversation.json"
WORK = DATA/"workspace"
CODEX_HOME = DATA/"codex-home"
for directory in (WORK, CODEX_HOME, DATA/"history", SETTINGS.parent):
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)

def autostart(enabled):
    if enabled:
        AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        executable = str(Path.home()/".local/bin/skelly")
        quoted = '"' + executable.replace("\\", "\\\\").replace('"', '\\"').replace('%','%%').replace('$','\\$').replace('`','\\`') + '"'
        AUTOSTART.write_text("[Desktop Entry]\nType=Application\nName=Skelly\nExec="+quoted+"\nTerminal=false\n", encoding="utf-8")
    else:
        AUTOSTART.unlink(missing_ok=True)

class Transport:
    def __init__(self, owner):
        self.owner = owner
        self.proc = QProcess(owner)
        self.proc.readyReadStandardOutput.connect(self.read)
        self.proc.readyReadStandardError.connect(lambda: self.proc.readAllStandardError())
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.process_error)
        self.buffer = b""
        self.session = None
        self.after = None

    def begin(self, callback):
        if self.owner.settings.get("offline"):self.owner.notice("Mode hors ligne actif.");return
        if self.session and self.session.ready:
            callback()
            return
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.owner.notice("Codex démarre, réessaie dans un instant.")
            return
        path = os.environ.get("PATH","") + ":" + ":".join(str(Path.home()/d) for d in (".local/bin",".codex/bin","bin"))
        binary = shutil.which("codex", path=path)
        if not binary:
            self.owner.notice("Codex introuvable. Relance install.sh pour l'installer.")
            return
        self.after = callback
        self.buffer = b""
        self.session = Session(self.send, self.event, WORK)
        env = QProcessEnvironment()
        system = QProcessEnvironment.systemEnvironment()
        for key in ("HOME","USER","LOGNAME","LANG","LC_ALL","LC_CTYPE","XDG_RUNTIME_DIR","DISPLAY","WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS","SSL_CERT_FILE","SSL_CERT_DIR","TMPDIR","TERM"):
            if system.contains(key):env.insert(key,system.value(key))
        env.insert("PATH",path)
        env.insert("CODEX_HOME", str(CODEX_HOME))
        for key in ("OPENAI_API_KEY","CODEX_API_KEY","OPENAI_BASE_URL","CODEX_BASE_URL"):
            env.remove(key)
        self.proc.setProcessEnvironment(env)
        self.proc.setWorkingDirectory(str(WORK))
        self.proc.start(binary, ["app-server","--listen","stdio://"])
        if self.proc.waitForStarted(2500):
            self.session.initialize()
        else:
            self.owner.notice("Impossible de démarrer Codex.")

    def send(self, message):
        self.proc.write((json.dumps(message, ensure_ascii=False)+"\n").encode())

    def read(self):
        self.buffer += bytes(self.proc.readAllStandardOutput())
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n",1)
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if self.session and isinstance(msg,dict):
                self.session.receive(msg)

    def event(self, kind, value):
        if kind == "ready":
            callback, self.after = self.after, None
            if callback:
                callback()
        else:
            self.owner.codex_event(kind,value)

    def process_error(self, _):
        self.owner.notice("Erreur du processus Codex. Aucun nouvel envoi automatique.")

    def finished(self,*args):
        if self.session and self.session.busy:
            self.session.finish("Codex s'est arrêté.")
        self.session = None
        self.after = None
        self.owner.logging_out=False
        self.owner.connected = False
        self.owner.refresh()

    def stop(self):
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.terminate()
            if not self.proc.waitForFinished(800):
                self.proc.kill()
                self.proc.waitForFinished(800)

DURATIONS = {0:[280,110,110,140,140,320],1:[120]*7+[220],2:[120]*7+[220],3:[140,140,140,280],4:[140,140,140,140,280],5:[140]*7+[240],6:[150]*5+[260],7:[120]*5+[220],8:[150]*5+[280]}

class SkellyChatInput(QPlainTextEdit):
    sendRequested=pyqtSignal()
    filesDropped=pyqtSignal(list)
    def dragEnterEvent(self,event):
        if local_paths(event):event.acceptProposedAction()
        else:super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if local_paths(event):event.acceptProposedAction()
        else:super().dragMoveEvent(event)
    def dropEvent(self,event):
        paths=local_paths(event)
        if paths:self.filesDropped.emit(paths);event.acceptProposedAction()
        else:super().dropEvent(event)

    def keyPressEvent(self,event):
        is_enter=event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter)
        if is_enter and not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.sendRequested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

def chat_html(messages,live,dark=False):
    colors = {
        True: {"user":("#243b55","#e8f4ff","#8bc6ff"),"assistant":("#30343b","#f4f4f5","#e2bded")},
        False: {"user":("#e2effd","#172c43","#205a96"),"assistant":("#f1edf4","#24202b","#77418a")}
    }[dark]
    blocks=[]
    items=list(messages)
    if live:
        items.append({"role":"assistant","text":live})
    for message in items:
        user=message.get("role")=="user"
        role="user" if user else "assistant"
        name="Toi" if user else "Skelly"
        bg,fg,accent=colors[role]
        body=escape(str(message.get("text",""))).replace("\n","<br>")
        align="right" if user else "left"
        blocks.append(
            f'<table align="{align}" width="88%" border="0" cellpadding="12" cellspacing="0">'
            f'<tr><td bgcolor="{bg}"><p style="margin:0 0 7px 0;color:{accent};font-weight:bold;font-size:10pt;">{name}</p>'
            f'<p style="margin:0;color:{fg};font-size:11pt;">{body}</p></td></tr></table>'
            '<p style="margin:0;font-size:5pt;">&nbsp;</p>'
        )
    return '<html><body>'+''.join(blocks)+'</body></html>'

def chat_position_for(screen, mascot, window, preferred=None):
    """Integer rectangle geometry, independent of Qt; use the least overlapping placement."""
    sx,sy,sw,sh=screen; mx,my,mw,mh=mascot; ww,wh=window
    gap=24
    def clamp(x,y):
        return (max(sx,min(x,sx+sw-ww)), max(sy,min(y,sy+sh-wh)))
    def overlap(pos,padding=gap):
        x,y=pos
        return max(0,min(x+ww,mx+mw+padding)-max(x,mx-padding))*max(0,min(y+wh,my+mh+padding)-max(y,my-padding))
    if preferred is not None:
        pos=clamp(*preferred)
        if pos==tuple(preferred) and overlap(pos,0)==0:return pos
    left=(mx-gap-ww,my+(mh-wh)//2)
    right=(mx+mw+gap,my+(mh-wh)//2)
    above=(mx+(mw-ww)//2,my-gap-wh)
    below=(mx+(mw-ww)//2,my+mh+gap)
    sides=[left,right] if mx-sx>=sx+sw-(mx+mw) else [right,left]
    candidates=[clamp(*p) for p in sides+[above,below,(sx,sy),(sx+sw-ww,sy),(sx,sy+sh-wh),(sx+sw-ww,sy+sh-wh)]]
    return min(candidates,key=lambda p:(overlap(p,0),overlap(p)))

class Skelly(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint|Qt.WindowType.Tool|Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.settings = read_json(SETTINGS, {})
        if not isinstance(self.settings,dict):self.settings={}
        self.settings.setdefault("signed_out",True)
        self.captures=tempfile.TemporaryDirectory();self.local_process=None;self.reply="";self.quota="";self.meters_data=[]
        self.model_catalog = []
        self.history_store=HistoryStore(DATA)
        self.history=self.history_store.active()
        self.temporary=False
        self.normal_record=None
        self.memory=MemoryStore(DATA)
        self.history_panel=None
        self.attachments=None
        self.messages = self.history.get("messages",[])
        self.thread = self.history.get("thread")
        self.live = ""
        self.logging_out=False
        self.connected = False
        self.busy = False
        self.art_base = BASE
        from character_pack import selected_base
        self.art_base = selected_base(self.settings, DATA, BASE)
        self.sheet = QPixmap(str(self.art_base/"assets/skelly.png"))
        if self.sheet.size().width()!=1536 or self.sheet.size().height()!=2288:
            raise RuntimeError("Planche Skelly manquante ou invalide.")
        self.icon = QIcon(str(self.art_base/"assets/icon.png"))
        self.setWindowIcon(self.icon)
        self.setWindowTitle("Skelly — Mascotte")
        self.row=0; self.frame=0; self.once=None; self.drag=None
        self.last_cursor=QCursor.pos(); self.gaze_until=0
        self.transport=Transport(self)
        self.resize_art()
        self.place()
        self.anim=QTimer(self); self.anim.setSingleShot(True); self.anim.timeout.connect(self.tick); self.anim.start(280)
        self.mouse=QTimer(self); self.mouse.timeout.connect(self.follow); self.mouse.start(100)
        self.dialog=None
        self.life=Life(self,self.art_base)
        self.dictation=Dictation(self,DATA)
        self.shortcut_server=ShortcutServer(self,DATA)
        self.motion=motion.Stage(self,self.art_base)
        self.smart=SmartMotion(self,self.art_base,DATA)
        self.tray=None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(self.icon,self)
            self.tray.setToolTip("Skelly")
            self.tray.setContextMenu(self.menu())
            self.tray.activated.connect(lambda reason: self.show_chat() if reason==QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()
    def save(self):
        atomic_json(SETTINGS,self.settings)
    def save_history(self):
        self.history.update(thread=self.thread,messages=self.messages,updated=history_now())
        if self.temporary:return
        self.history_store.save(self.history)
        if self.history_panel and self.history_panel.isVisible():self.history_panel.refresh()
    def resize_art(self):
        h=max(100,min(360,int(self.settings.get("size",208))))
        self.setFixedSize(round(h*192/208),h)
    def place(self):
        screens=QApplication.screens()
        p=self.settings.get("position")
        if isinstance(p,list) and len(p)==2 and any(s.availableGeometry().contains(QPoint(*p)) for s in screens):
            self.move(QPoint(*p))
        else:
            r=QApplication.primaryScreen().availableGeometry()
            self.move(r.right()-self.width()-24,r.bottom()-self.height()-16)
    def hideEvent(self,event):
        if getattr(self,"smart",None):
            self.smart.stop();self.smart.poller.stop();self.smart.cache.clear()
            self.smart.bridge.stop()
        if hasattr(self,"anim"):self.anim.stop()
        if hasattr(self,"mouse"):self.mouse.stop()
        super().hideEvent(event)
    def showEvent(self,event):
        super().showEvent(event)
        if hasattr(self,"anim") and not self.anim.isActive():self.anim.start(280)
        if hasattr(self,"mouse") and not self.mouse.isActive():self.mouse.start(100)
        if getattr(self,"smart",None):
            if not self.smart.poller.isActive():self.smart.poller.start(1500)
            QTimer.singleShot(450,lambda:self.smart.configure() if self.isVisible() else None)
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        if getattr(self,"smart",None) and self.smart.draw(painter):return
        if self.motion.draw(painter):return
        if hasattr(self,"life") and self.life.paint(painter):return
        cell=self.sheet.copy(self.frame*192,self.row*208,192,208)
        painter.drawPixmap(self.rect(),cell)
    def mode(self,row,once=False):
        self.row=row; self.frame=0; self.once=row if once else None
        self.update(); self.anim.start(DURATIONS[row][0])
    def tick(self):
        if self.row>=9:
            self.mode(7 if self.busy else 0)
            return
        durations=DURATIONS[self.row]
        self.frame+=1
        if self.frame>=len(durations):
            if self.once is not None:
                self.mode(7 if self.busy else 0)
                return
            self.frame=0
        self.update(); self.anim.start(durations[self.frame])
    def follow(self):
        pos=QCursor.pos()
        if pos==self.last_cursor:
            return
        self.last_cursor=pos
        if getattr(self,"smart",None) and self.smart.moving:return
        self.life.pointer(pos)
        if self.life.walk_target is not None or self.life.pose:return
        if self.busy or self.drag or self.once is not None or not self.settings.get("gaze",True):
            return
        center=self.mapToGlobal(self.rect().center())
        dx=pos.x()-center.x(); dy=pos.y()-center.y()
        if dx*dx+dy*dy<25:
            return
        angle=round((math.degrees(math.atan2(dx,-dy))%360)/22.5)%16
        self.row=9+angle//8; self.frame=angle%8
        self.update(); self.anim.start(900)
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:
            if getattr(self,"smart",None):self.smart.pause()
            if self.motion.index is not None:self.motion.stop()
            self.life.activity(); self.life.stop_walk()
            self.drag=(e.globalPosition().toPoint(), self.pos(),False)
            e.accept()
    def mouseMoveEvent(self,e):
        if self.drag:
            origin, previous, moved=self.drag
            diff=e.globalPosition().toPoint()-origin
            if diff.manhattanLength()>5 or moved:
                if not moved:
                    self.mode(1 if diff.x()>=0 else 2)
                self.drag=(origin,previous,True)
                self.move(previous+diff)
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton and self.drag:
            moved=self.drag[2]; self.drag=None
            self.mode(7 if self.busy else 0)
            if moved:
                self.settings["position"]=[self.x(),self.y()]; self.save()
            else:
                if not self.life.tap():self.show_chat()
    def contextMenuEvent(self,e):
        self.smart.pause(1)
        menu=self.menu()
        try:menu.exec(e.globalPos())
        finally:
            menu.deleteLater()
            if self.smart.preview_pending:QTimer.singleShot(0,self.smart.run_preview)
    def menu(self):
        m=QMenu(self)
        m.addAction("Parler à Skelly",self.show_chat)
        self.smart.menu(m)
        from character_pack import character_menu
        character_menu(self,m,DATA,BASE)
        self.life.menu(m)
        m.addSeparator()
        ui.configure(self,m.addMenu("Outils et réglages"),DATA)
        if self.tray or self.isVisible():
            act=m.addAction("Masquer Skelly" if self.isVisible() else "Afficher Skelly",self.smart.toggle_visible)
            m.aboutToShow.connect(lambda:act.setText("Masquer Skelly" if self.isVisible() else "Afficher Skelly"))
        m.addAction("Quitter",self.quit)
        return m
    def remember_chat(self,*_):
        if not self.dialog:return
        d=self.dialog
        if d.isMinimized() or d.isMaximized():return
        pos=d.frameGeometry().topLeft()
        self.settings["chat_position"]=[pos.x(),pos.y()]
        self.settings["chat_size"]=[d.width(),d.height()]
        try:self.save()
        except OSError as exc:print("Position conversation :",exc,file=sys.stderr)

    def place_chat(self,prefer_current=False):
        if not self.dialog or self.dialog.isMaximized() or self.dialog.isMinimized():return
        d=self.dialog
        mascot=self.frameGeometry()
        screen=QApplication.screenAt(mascot.center()) or QApplication.primaryScreen()
        stored=self.settings.get("chat_position")
        if prefer_current:
            pos=d.frameGeometry().topLeft()
            preferred=[pos.x(),pos.y()]
        else:
            preferred=stored if isinstance(stored,list) and len(stored)==2 and all(isinstance(v,int) for v in stored) else None
        if preferred:
            frame=d.frameGeometry()
            candidate=QApplication.screenAt(QPoint(preferred[0]+frame.width()//2,preferred[1]+frame.height()//2))
            if candidate:
                r=candidate.availableGeometry()
                trial=QRect(preferred[0],preferred[1],frame.width(),frame.height())
                if r.contains(trial) and not trial.intersects(mascot):
                    d.move(*preferred);return
        r=screen.availableGeometry()
        # A previously enlarged dialogue must fit on the current screen.
        if d.width()>r.width()-16 or d.height()>r.height()-48:
            d.resize(min(d.width(),max(320,r.width()-24)),min(d.height(),max(280,r.height()-52)))
        frame=d.frameGeometry()
        ww=max(frame.width(),d.width());wh=max(frame.height(),d.height())
        x,y=chat_position_for((r.x(),r.y(),r.width(),r.height()),(mascot.x(),mascot.y(),mascot.width(),mascot.height()),(ww,wh),preferred)
        d.move(x,y)

    def show_mascot(self):
        self.smart.show()
    def show_chat(self):
        if not self.isVisible():self.show_mascot()
        else:self.smart.pause();self.smart.restore_size()
        self.life.activity()
        if not self.dialog:
            # Independent window: KDE must not centre it over the mascot parent.
            d=DropChatDialog(None,Qt.WindowType.Window)
            d.setWindowIcon(self.icon)
            d.setWindowTitle("Skelly")
            size=self.settings.get("chat_size",[530,600])
            if not isinstance(size,list) or len(size)!=2 or not all(isinstance(v,int) and v>0 for v in size):size=[530,600]
            d.resize(*size)
            d.finished.connect(self.remember_chat)
            d.setObjectName("SkellyChat"); d.setMinimumSize(380,420)
            layout=QVBoxLayout(d);layout.setContentsMargins(16,14,16,12);layout.setSpacing(10)
            theme=self.settings.get("chat_theme","violet")
            top=QHBoxLayout();top.setSpacing(8)
            avatar=QLabel(); avatar.setFixedSize(44,44)
            avatar.setPixmap(QPixmap(str(self.art_base/"assets/icon.png")).scaled(44,44,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            avatar.setAlignment(Qt.AlignmentFlag.AlignCenter);top.addWidget(avatar)
            titles=QVBoxLayout();titles.setSpacing(1);name=QLabel("Skelly");name.setObjectName("ChatName");titles.addWidget(name)
            self.status=QLabel();self.status.setObjectName("ChatMuted");titles.addWidget(self.status)
            top.addLayout(titles,1)
            self.login_btn=QPushButton("Se connecter");self.login_btn.setAutoDefault(False);self.login_btn.clicked.connect(self.account_button);top.addWidget(self.login_btn)
            history_btn=QPushButton("☰");history_btn.setToolTip("Historique des conversations");history_btn.setAccessibleName("Historique");history_btn.clicked.connect(self.toggle_history);history_btn.setAutoDefault(False);top.addWidget(history_btn)
            history_btn.setText("Historique")
            new=QPushButton("＋ Nouveau");new.clicked.connect(self.new_chat);top.addWidget(new)
            tools_button=QPushButton("Menu");tools_menu=QMenu(tools_button)
            self.temp_action=ui.configure(self,tools_menu,DATA)
            tools_button.setMenu(tools_menu);top.addWidget(tools_button)
            for button in (new,tools_button):button.setAutoDefault(False)
            layout.addLayout(top)
            divider=QFrame();divider.setObjectName("ChatDivider");divider.setFixedHeight(1);layout.addWidget(divider)
            self.temp_label=QLabel("Conversation temporaire · ni historique local, ni mémoire");self.temp_label.setObjectName("ChatMuted");self.temp_label.setWordWrap(True);layout.addWidget(self.temp_label);self.temp_label.hide()
            body=QHBoxLayout();body.setSpacing(6)
            self.history_panel=HistoryPanel(self,self.history_store);body.addWidget(self.history_panel);self.history_panel.hide()
            self.transcript=ChatTranscript(theme);self.transcript.owner=self;body.addWidget(self.transcript,1);layout.addLayout(body,1)
            self.info=QLabel("");self.info.setObjectName("ChatMuted");self.info.setWordWrap(True);layout.addWidget(self.info)
            composer=QFrame();composer.setObjectName("ChatComposer")
            compose=QVBoxLayout(composer);compose.setContentsMargins(10,8,10,8);compose.setSpacing(4)
            self.input=SkellyChatInput();self.input.setObjectName("ChatInput")
            self.input.setPlaceholderText("Écris à Skelly…");self.input.setToolTip("Entrée pour envoyer · Maj + Entrée pour revenir à la ligne")
            self.quote_btn=QPushButton();self.quote_btn.clicked.connect(self.clear_quote);self.quote_btn.hide();compose.addWidget(self.quote_btn)
            self.attachments=AttachmentPanel();compose.addWidget(self.attachments);self.attachments.changed.connect(self.refresh)
            self.input.filesDropped.connect(self.attachments.add);d.filesDropped.connect(self.attachments.add)
            self.input.setMaximumHeight(104);self.input.setMinimumHeight(64);self.input.sendRequested.connect(self.submit);self.input.textChanged.connect(self.life.activity);self.input.textChanged.connect(self.motion.typing);compose.addWidget(self.input)
            buttons=QHBoxLayout();buttons.setSpacing(6)
            attach=QPushButton("📎 Joindre");attach.setToolTip("Joindre un document ou une image");attach.setAutoDefault(False);attach.clicked.connect(self.attachments.choose);buttons.addWidget(attach)
            self.attachments.list.itemDoubleClicked.connect(lambda item:ui.preview(self,item.data(Qt.ItemDataRole.UserRole)) if item.data(Qt.ItemDataRole.UserRole) else None)
            scan=QPushButton("Vision");menu=QMenu(scan);menu.addAction("Capturer et entourer…",lambda:ui.capture(self));menu.addAction("Extraire le texte d’une image…",lambda:ui.ocr(self));scan.setMenu(menu);buttons.addWidget(scan)
            self.resume=QPushButton("Continuer");self.resume.hide();self.resume.clicked.connect(self.continue_answer);buttons.addWidget(self.resume)
            mic=QPushButton("🎙 Dicter");mic.setAutoDefault(False);buttons.addWidget(mic)
            buttons.addStretch(1)
            self.stop_btn=QPushButton("Arrêter");self.stop_btn.setAutoDefault(False);self.stop_btn.clicked.connect(self.cancel);buttons.addWidget(self.stop_btn)
            self.send_btn=QPushButton("↑");self.send_btn.setObjectName("ChatSend");self.send_btn.setFixedSize(36,36);self.send_btn.setAutoDefault(False);self.send_btn.setAccessibleName("Envoyer");self.send_btn.setToolTip("Envoyer · Entrée");self.send_btn.clicked.connect(self.submit);buttons.addWidget(self.send_btn)
            compose.addLayout(buttons);layout.addWidget(composer)
            mic_status=QLabel();mic_status.setObjectName("ChatMuted");mic_status.setWordWrap(True);layout.addWidget(mic_status)
            from picker import Picker
            self.picker=Picker(self,layout)
            self.meters=gauges.Meters();layout.addWidget(self.meters,0,Qt.AlignmentFlag.AlignHCenter)
            self.dictation.bind(mic,mic_status);mic_status.clear()
            d.finished.connect(self.dictation.cancel)
            d.finished.connect(self.temp_closed)
            style_dialog(d,theme)
            QShortcut(QKeySequence("Ctrl+Return"),d,activated=self.submit)
            self.dialog=d
            QShortcut(QKeySequence("Ctrl+F"),d,activated=self.find_chat)
        self.refresh()
        was_visible=self.dialog.isVisible() and not self.dialog.isMinimized()
        if not was_visible:
            self.dialog.showNormal()
            self.place_chat()
            # Some window managers finish initial placement asynchronously.
            QTimer.singleShot(80,lambda:self.place_chat(True) if self.dialog and self.dialog.isVisible() else None)
        self.dialog.raise_(); self.dialog.activateWindow(); self.input.setFocus()
    def find_chat(self):
        if self.temporary:return
        if not self.history_panel.isVisible():self.toggle_history()
        self.history_panel.search.setFocus()
    def clear_quote(self):
        self.reply="";self.quote_btn.hide()
    def continue_answer(self):
        if self.input.toPlainText() or self.attachments.files:return
        self.input.setPlainText("Continue ta réponse interrompue sans répéter le début.")
        self.resume.hide();self.submit()
    def toggle_chat(self):
        if self.dialog and self.dialog.isVisible() and not self.dialog.isMinimized():
            self.dialog.close()
        else:self.show_chat()
    def toggle_history(self):
        if self.temporary:self.notice("Quitte le mode temporaire pour accéder à ton historique.");return
        if not self.history_panel:return
        visible=not self.history_panel.isVisible()
        self.history_panel.setVisible(visible)
        if visible:
            self.history_panel.refresh()
            if self.dialog.width()<730:self.dialog.resize(730,self.dialog.height());self.place_chat(True)
    def resources(self):
        ResourceDialog(self.dialog or self).exec()
    def install_update(self):
        choose_update(self,BASE,DATA)
    def toggle_temporary(self):
        if not self.dialog:self.show_chat()
        if not self.can_change_chat():return
        if self.temporary:
            self.exit_temporary()
        else:
            self.save_history()
            self.normal_record=self.history
            self.temporary=True
            if self.history_panel:self.history_panel.hide()
            self.load_chat_record(blank_chat());self.notice("Conversation temporaire. Pas d'historique Skelly ni de mémoire. Le moteur choisi reste actif.")
    def exit_temporary(self):
        if not self.temporary:return
        # Terminate app-server to discard its in-memory ephemeral conversation.
        if self.local_process:
            proc=self.local_process;self.local_process=None;proc.kill();self.busy=False
        self.transport.stop()
        record=self.normal_record or self.history_store.active()
        self.normal_record=None;self.temporary=False
        self.load_chat_record(record);self.notice("Conversation normale restaurée.")
    def temp_closed(self,*_):
        if self.temporary:self.exit_temporary()
    def set_chat_theme(self,theme):
        if theme not in THEME_LABELS:return
        QTimer.singleShot(100,lambda:self.apply_look(theme))
    def apply_look(self,theme):
        if QApplication.activePopupWidget():
            QTimer.singleShot(150,lambda:self.apply_look(theme));return
        previous=self.settings.get("chat_theme","violet")
        try:
            if self.dialog:
                style_dialog(self.dialog,theme);self.transcript.change_theme(theme)
            self.settings["chat_theme"]=theme
            self.refresh();self.save()
        except Exception as e:
            self.settings["chat_theme"]=previous
            sys.excepthook(*sys.exc_info());self.notice("Thème indisponible.")
    def refresh(self):
        if not self.dialog:
            return
        self.temp_label.setVisible(self.temporary)
        self.temp_action.setText("Quitter le mode temporaire" if self.temporary else "Conversation temporaire")
        self.status.setText("● Hors ligne" if self.settings.get("offline") else "● "+("Répond…" if self.busy else "Connectée" if self.connected else "Non connectée"))
        c=palette_for(self.settings.get("chat_theme","violet"))
        self.status.setStyleSheet("color:"+ (c["online"] if self.connected else c["muted"])+";font-size:11px;")
        self.picker.refresh()
        self.login_btn.setVisible(not self.settings.get("offline"))
        self.login_btn.setText("Se déconnecter" if self.connected else "Se connecter")
        self.login_btn.setEnabled(not self.busy and not self.logging_out)
        self.meters.render(self.meters_data if self.connected and not self.settings.get("offline") else [])
        self.send_btn.setEnabled(not self.busy and not self.dictation.busy and not self.attachments.loading)
        self.resume.setEnabled(not self.busy)
        self.stop_btn.setEnabled(self.busy);self.stop_btn.setVisible(self.busy)
        self.transcript.update_messages(self.messages,self.live,self.busy)
        self.info.setVisible(bool(self.info.text()))
    def notice(self, value):
        if self.dialog:
            self.info.setTextFormat(Qt.TextFormat.PlainText);self.info.setText(str(value));self.info.setVisible(bool(value))
        else:
            print(value,file=sys.stderr)
    def account_button(self):
        if self.logging_out or self.busy:return
        if not self.connected:return self.login()
        session=self.transport.session
        if not session or not session.ready:
            self.notice("Session indisponible. Réessaie dans un instant.");return
        self.logging_out=True;self.refresh()
        def done(result,error):
            self.logging_out=False
            if error is not None:
                self.notice("Déconnexion non confirmée par Codex. Réessaie.");self.refresh();return
            self.connected=False;self.meters_data=[];self.quota=""
            self.settings["signed_out"]=True;self.save()
            self.notice("Déconnectée de ChatGPT. Les fonctions locales restent disponibles.")
            self.refresh()
            QTimer.singleShot(0,lambda:self.transport.stop() if self.transport.session is session else None)
        session.request("account/logout",None,done)
    def login(self):
        self.notice("Connexion à ChatGPT…")
        self.transport.begin(lambda:self.transport.session.login())
    def submit(self):
        if self.busy or not self.dialog or self.dictation.busy or self.attachments.loading:return
        prompt=self.input.toPlainText().strip()
        files=list(self.attachments.files)
        if not prompt and not files:return
        command=memory_command(prompt) if not files else None
        if command is not None:
            if self.temporary:self.notice("La mémoire est désactivée en conversation temporaire.");return
            if not command:self.notice("Indique l'information à mémoriser.");return
            try:
                self.memory.add(command);self.input.clear()
                self.notice("Information enregistrée localement dans la mémoire de Skelly.")
            except (OSError,ValueError) as exc:self.notice(str(exc))
            return
        if self.logging_out or (self.settings.get("signed_out") and not self.settings.get("offline")):
            self.notice("Clique sur Se connecter pour envoyer un message à ChatGPT.");return
        record_id=self.history.get("id")
        count=sum(len(f.get("text","")) for f in files)
        if not self.settings.get("offline") and files:
            question=f"{len(files)} pièce(s) jointe(s), {count:,} caractères extraits. Les données seront transmises à Codex et utiliseront ton quota. Continuer ?"
            if QMessageBox.question(self.dialog,"Envoyer pour analyse IA ?",question)!=QMessageBox.StandardButton.Yes:return
        try:payload,extra,display=compose_attachments(prompt,files)
        except (OSError,ValueError) as exc:self.notice(str(exc));return
        if self.reply:
            display="↪ "+self.reply+"\n\n"+display
            payload="Message cité pour contexte : "+self.reply+"\n\n"+payload
        if self.settings.get("offline"):
            if extra:self.notice("En local, utilise Vision pour extraire le texte.");return
            ui.local(self,self.memory.payload(payload,not self.temporary and self.settings.get("memory_enabled",False)),display);self.clear_quote();return
        if self.reply and any(m.get("local") for m in self.messages):
            if QMessageBox.question(self.dialog,"Citation","Envoyer cette citation locale à Codex ?")!=QMessageBox.StandardButton.Yes:return
        def go():
            def checked(ok):
                if not ok:
                    self.notice("Connecte-toi d'abord à ChatGPT. Aucun message envoyé.");return
                if self.busy or self.dictation.busy or self.history.get("id")!=record_id or self.input.toPlainText().strip()!=prompt or self.attachments.files!=files or self.attachments.loading:return
                persona=self.settings.get("personality",DEFAULT_PERSONA)
                enriched=self.memory.payload(payload,not self.temporary and self.settings.get("memory_enabled",False))
                if self.transport.session.submit(enriched,persona,self.thread,self.settings.get("model"),self.settings.get("effort"),extra,ephemeral=self.temporary):
                    self.messages.append({"role":"user","text":display,"time":datetime.datetime.now().astimezone().isoformat(timespec="seconds")})
                    self.messages[-1]["images"]=[x["path"] for x in extra]
                    if not self.temporary:self.messages[-1]["sent"]=persona+"\n"+enriched+"\n"+"\n".join(self.messages[-1]["images"])
                    self.clear_quote();self.resume.hide();self.input.clear();self.attachments.clear();self.save_history();self.refresh()
            self.transport.session.verify(checked)
        self.transport.begin(go)
    def cancel(self):
        self.resume.show();self.resume.setEnabled(False)
        if self.local_process:self.local_process.kill();return
        if self.transport.session:self.transport.session.interrupt()
    def codex_event(self,kind,value):
        if kind=="account":
            if self.logging_out:return
            was=self.connected
            self.connected=bool(value and value.get("type")=="chatgpt")
            if self.connected and self.settings.pop("signed_out",False):self.save()
            if self.connected and not was and self.transport.session:
                ui.quota(self)
                if self.dialog:QTimer.singleShot(0,self.picker.fetch)
            if self.connected:self.notice("Compte ChatGPT connecté. Envoie un message quand tu veux.")
        elif kind=="login_url":
            url=QUrl(value or "")
            if url.scheme()=="https" and url.host() in ("auth.openai.com","chatgpt.com","auth0.openai.com"):
                QDesktopServices.openUrl(url)
                self.notice("Termine la connexion dans ton navigateur, puis reviens ici.")
            else:self.notice("Lien de connexion invalide.")
        elif kind=="busy":
            self.busy=value
            if value:self.mode(7)
        elif kind=="thread":
            self.thread=value; self.save_history()
        elif kind=="delta":
            self.live=value
        elif kind=="done":
            if value["text"]:self.messages.append({"role":"assistant","text":value["text"],"time":datetime.datetime.now().astimezone().isoformat(timespec="seconds")})
            self.live=""; self.save_history()
            self.mode(5 if value["error"] else 8,True)
            self.notice(value["error"] or "Réponse terminée.")
            if self.transport.session and self.transport.session.ready and not self.temporary and not value["error"]:ui.quota(self)
        elif kind=="notice":self.notice(value)
        self.refresh()
    def can_change_chat(self):
        if self.busy or self.dictation.busy:return False
        if self.dialog and (self.input.toPlainText().strip() or self.attachments.files or self.attachments.loading):
            if QMessageBox.question(self.dialog,"Changer de conversation ?","Le brouillon et les pièces jointes non envoyées seront retirés.")!=QMessageBox.StandardButton.Yes:return False
        return True
    def load_chat_record(self,record):
        self.history=record;self.messages=record.get("messages",[]);self.thread=record.get("thread");self.live=""
        if self.dialog:
            self.clear_quote();self.resume.hide();self.transcript.clear_rows();self.input.clear();self.attachments.clear();self.dialog.setWindowTitle("Skelly — Temporaire" if self.temporary else "Skelly — "+title_for(record));self.refresh()
            if self.history_panel and not self.temporary:self.history_panel.refresh()
    def new_chat(self):
        if not self.can_change_chat():return
        if self.temporary:
            self.transport.stop();self.load_chat_record(blank_chat());self.notice("Nouvelle conversation temporaire.");return
        try:self.save_history();self.load_chat_record(self.history_store.new(self.history));self.notice("Nouvelle conversation. L'ancienne est archivée localement.")
        except OSError as exc:self.notice(str(exc))
    def open_archive(self,path):
        if self.temporary:return
        if not self.can_change_chat():return
        try:self.save_history();self.load_chat_record(self.history_store.switch(self.history,path));self.notice("Conversation restaurée. Tu peux reprendre les échanges.")
        except (OSError,ValueError) as exc:self.notice(str(exc))
    def preferences(self):
        d=QDialog(self,Qt.WindowType.Window); d.setWindowTitle("Paramètres de Skelly"); d.resize(470,720)
        layout=QVBoxLayout(d)
        auto=QCheckBox("Démarrer Skelly automatiquement avec Fedora"); auto.setChecked(AUTOSTART.exists()); layout.addWidget(auto)
        gaze=QCheckBox("Regarder vers la souris si KDE le permet"); gaze.setChecked(self.settings.get("gaze",True)); layout.addWidget(gaze)
        layout.addWidget(QLabel("Taille de Skelly (pixels)"))
        size=QSpinBox(); size.setRange(100,360); size.setValue(self.settings.get("size",208)); layout.addWidget(size)
        layout.addWidget(QLabel("Modèle Codex"))
        models=QComboBox(); layout.addWidget(models)
        effort=QComboBox(); layout.addWidget(QLabel("Niveau de raisonnement")); layout.addWidget(effort)
        load=QPushButton("Actualiser les modèles disponibles"); layout.addWidget(load)
        model_info=QLabel("La liste dépend de ton compte. Aucun message IA n'est envoyé."); model_info.setWordWrap(True); layout.addWidget(model_info)
        saved_model=self.settings.get("model") or ""
        saved_effort=self.settings.get("effort") or ""
        initializing=True
        def efforts():
            previous=effort.currentData() or saved_effort
            effort.clear()
            item=models.currentData() or {}
            options=item.get("supportedReasoningEfforts", [])
            default=item.get("defaultReasoningEffort") or ""
            labels={"minimal":"Minimal","low":"Faible (Low)","medium":"Moyen (Medium)","high":"Élevé (High)","xhigh":"Très élevé (XHigh)","none":"Sans raisonnement","max":"Maximum"}
            if not options:
                effort.addItem("Par défaut", "")
                if saved_effort and item.get("model")==saved_model:
                    effort.addItem(labels.get(saved_effort,saved_effort),saved_effort)
            else:
                for option in options:
                    value=option.get("reasoningEffort")
                    if value:
                        effort.addItem(labels.get(value,value)+( " (par défaut)" if value==default else ""),value)
            idx=effort.findData(previous)
            if idx<0: idx=effort.findData(default)
            effort.setCurrentIndex(max(0,idx))
        def populate(catalog):
            current=(models.currentData() or {}).get("model") or saved_model
            models.blockSignals(True); models.clear()
            if not catalog:
                if saved_model:
                    models.addItem(self.settings.get("model_name") or saved_model,{"model":saved_model})
                else:
                    models.addItem("Par défaut (Codex)",{})
            else:
                for item in catalog:
                    label=item.get("displayName") or item["model"]
                    models.addItem(label+(" (par défaut)" if item.get("isDefault") else ""),item)
                if current and not any(m["model"]==current for m in catalog):
                    model_info.setText("Le modèle précédemment choisi n'est plus listé. Choisis un modèle disponible.")
            chosen=next((i for i in range(models.count()) if (models.itemData(i) or {}).get("model")==current),-1)
            if chosen<0:
                chosen=next((i for i in range(models.count()) if (models.itemData(i) or {}).get("isDefault")),0)
            models.setCurrentIndex(chosen); models.blockSignals(False); efforts()
        def loaded(catalog,error):
            if not d.isVisible():
                return
            load.setEnabled(True)
            if error:
                model_info.setText(str(error))
                return
            self.model_catalog=catalog
            model_info.setText("Choisis un modèle et son niveau de raisonnement." if catalog else "Aucun modèle listé par Codex pour ce compte.")
            populate(catalog)
        def fetch():
            model_info.setText("Récupération du catalogue Codex…")
            self.transport.begin(lambda:self.transport.session.list_models(loaded))
        models.currentIndexChanged.connect(lambda _:efforts())
        load.clicked.connect(fetch)
        populate(self.model_catalog)
        layout.addWidget(QLabel("Personnalité et instructions"))
        persona=QPlainTextEdit(self.settings.get("personality",DEFAULT_PERSONA)); layout.addWidget(persona,1)
        save=QPushButton("Enregistrer"); layout.addWidget(save)
        def apply():
            try:
                autostart(auto.isChecked())
                self.settings.update(size=size.value(),gaze=gaze.isChecked(),personality=persona.toPlainText())
                item=models.currentData() or {}
                self.settings.update(model=item.get("model") or "", model_name=item.get("displayName") or item.get("model") or "", effort=effort.currentData() or "")
                self.save(); self.smart.restore_size(); self.resize_art(); self.refresh(); d.accept()
            except OSError as e:QMessageBox.warning(d,"Erreur",str(e))
        save.clicked.connect(apply); d.exec()
    def quit(self):
        if self.dialog and self.dialog.isVisible():self.remember_chat()
        if self.local_process:self.local_process.kill()
        self.dictation.shutdown();
        if self.attachments:self.attachments.close_pool()
        self.smart.close();self.motion.stop();self.life.close(); self.transport.stop(); QApplication.quit()

if __name__=="__main__":
    if hasattr(os,"geteuid") and os.geteuid()==0:raise SystemExit("Run Skelly as an ordinary user, not root.")
    app=QApplication(sys.argv)
    app.setApplicationName("Skelly"); app.setQuitOnLastWindowClosed(False)
    from PyQt6.QtCore import QLockFile
    lock=QLockFile(str(DATA/"instance.lock"))
    if not lock.tryLock(6000 if "--restart-wait" in sys.argv else 0):
        if "--show-chat" in sys.argv:send_toggle(DATA,True)
        elif "--toggle-chat" in sys.argv:send_toggle(DATA)
        elif "--restart-wait" not in sys.argv:send_toggle(DATA,mascot=True)
        sys.exit(0)
    gauges.setup(DATA)
    if not vault.prompt(DATA):sys.exit(0)
    skelly=Skelly(); skelly.show()
    if "--toggle-chat" in sys.argv or "--show-chat" in sys.argv:QTimer.singleShot(100,skelly.show_chat)
    sys.exit(app.exec())
