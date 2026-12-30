"""Read-only local KWin geometry feed. No titles, screenshots or external requests."""
import json,os,shutil,time,uuid
from pathlib import Path
from PyQt6.QtCore import QObject,QProcess,QTimer,pyqtSlot
from smart_logic import parse_snapshot

SCRIPT_NAME='skelly-smart-motion'
PATH='/SkellySmartMotion'
INTERFACE='org.skelly.SmartMotion'
# The only writable data is a geometry snapshot delivered to this process.
SCRIPT=r'''
var service = __SERVICE__, token = __TOKEN__;
var previous = "";
function own(w) { try { return String(w.caption) === "Skelly — Mascotte"; } catch(e) { return false; } }
function contains(list,value) {
  if (!list) return false;
  for (var i=0;i<list.length;i++) {
    if (list[i] === value) return true;
    try { if (list[i] && value && list[i].id !== undefined && list[i].id === value.id) return true; } catch(e){}
  }
  return false;
}
function visible(w) {
  try {
    if (!w || own(w) || w.minimized || w.deleted || w.hidden || w.hiddenByShowDesktop || w.desktopWindow || w.skipTaskbar && !w.dock && !w.dialog && !w.normalWindow) return false;
    if (w === workspace.activeWindow) return true;
    if (!w.normalWindow && !w.dialog && !w.dock && !w.fullScreen) return false;
    var ds=w.desktops;
    if (ds && ds.length && !w.onAllDesktops && !contains(ds,workspace.currentDesktop)) return false;
    var ac=w.activities;
    if (ac && ac.length && !contains(ac,workspace.currentActivity)) return false;
    return true;
  } catch(e) { return false; }
}
function windows(){ return typeof workspace.windowList === "function" ? workspace.windowList() : workspace.stackingOrder; }
function snapshot() {
  var ws=windows(), a=[], active=workspace.activeWindow;
  for(var i=0;i<ws.length && a.length<100;i++){
    var w=ws[i]; if(!visible(w))continue;
    var g=w.frameGeometry; if(!g||g.width<=0||g.height<=0)continue;
    a.push([Math.round(g.x),Math.round(g.y),Math.round(g.width),Math.round(g.height),w===active?1:0,w.dock?1:0,w.fullScreen?1:0]);
  }
  var msg=JSON.stringify({windows:a});
  if(msg===previous)return;
  previous=msg;
  // Do not wait for a reply in the script: one missed callback must never
  // freeze the geometry feed. Duplicate snapshots are still discarded.
  callDBus(service,"/SkellySmartMotion","org.skelly.SmartMotion","snapshot",token,msg);
}
function connectSignal(obj,key,fn){try{if(obj[key])obj[key].connect(fn);}catch(e){}}
function bind(w){
  if(own(w))return;
  var names=["frameGeometryChanged","minimizedChanged","fullScreenChanged","desktopsChanged","activitiesChanged","windowShown","windowHidden","hiddenChanged","hiddenByShowDesktopChanged"];
  for(var i=0;i<names.length;i++)connectSignal(w,names[i],snapshot);
}
var ws=windows(); for(var i=0;i<ws.length;i++)bind(ws[i]);
connectSignal(workspace,"windowAdded",function(w){bind(w);snapshot();});
connectSignal(workspace,"windowRemoved",snapshot);
connectSignal(workspace,"windowActivated",snapshot);
connectSignal(workspace,"currentDesktopChanged",snapshot);
connectSignal(workspace,"currentActivityChanged",snapshot);
connectSignal(workspace,"screensChanged",snapshot);
connectSignal(workspace,"showingDesktopChanged",snapshot);
snapshot();
'''

class Bridge(QObject):
    def __init__(self,parent,data):
        super().__init__(parent)
        self.data=Path(data);self.obs=[];self.ready=False;self.status='Non démarré';self.conn=None;self.proc=None
        self.enabled=False;self.token='';self.generation=0;self.restart_at=0
        self.watch=QTimer(self);self.watch.timeout.connect(self.check)
        self.started=0;self.received=0;self.last_received=0
    @pyqtSlot(str,str,result=bool)
    def snapshot(self,token,raw):
        if not self.enabled or token!=self.token:return False
        try:self.obs=parse_snapshot(raw)
        except Exception:return False
        self.ready=True;self.received+=1;self.last_received=time.monotonic();self.status='KWin connecté · géométrie locale';return True
    def start(self):
        if self.enabled:return
        self.enabled=True;self.generation+=1;self.ready=False;self.obs=[]
        if not shutil.which('busctl'):self.status='busctl absent';return
        try:
            from PyQt6.QtDBus import QDBusConnection
            self.conn=QDBusConnection.sessionBus()
            if not self.conn.isConnected():raise RuntimeError('D-Bus indisponible')
            opts=QDBusConnection.RegisterOption.ExportAllSlots
            if not self.conn.registerObject(PATH,INTERFACE,self,opts):raise RuntimeError('Endpoint D-Bus indisponible')
            self.token=uuid.uuid4().hex;self.status='Connexion à KWin…'
            self.script=self.data/'smart-motion-kwin.js'
            self.script.write_text(SCRIPT.replace('__SERVICE__',json.dumps(self.conn.baseService())).replace('__TOKEN__',json.dumps(self.token)),encoding='utf-8')
            os.chmod(self.script,0o600)
        except Exception as e:
            self.status='KWin indisponible : '+str(e);self.enabled=False
            if self.conn:
                try:self.conn.unregisterObject(PATH)
                except Exception:pass
            self.conn=None;return
        self.started=time.monotonic();self.watch.start(15000)
        self.call('unloadScript',['s',SCRIPT_NAME],lambda ok,out:self.load())
    def call(self,method,args,done):
        if not self.enabled:return
        stamp=self.generation
        p=QProcess(self);self.proc=p
        def finish(*_):
            if getattr(p,'_finished',False):return
            p._finished=True
            ok=p.exitCode()==0 and p.exitStatus()==QProcess.ExitStatus.NormalExit
            out=bytes(p.readAllStandardOutput()).decode(errors='replace')
            p.readAllStandardError()
            if self.proc is p:self.proc=None
            p.deleteLater()
            if self.enabled and self.generation==stamp:done(ok,out)
        p.finished.connect(finish)
        p.errorOccurred.connect(lambda _:finish())
        p.start('busctl',['--user','--timeout=2s','call','org.kde.KWin','/Scripting','org.kde.kwin.Scripting',method]+args)
    def load(self):
        self.call('loadScript',['ss',str(self.script),SCRIPT_NAME],self.loaded)
    def loaded(self,ok,out):
        if not ok or not out.startswith('i ') or not out.strip().split()[-1].isdigit():
            self.status='Script KWin non chargé · mode prudent';return
        self.call('start',[],lambda ok,out:self.running(ok))
    def running(self,ok):
        if not ok:self.status='Démarrage KWin refusé · mode prudent'
        elif not self.ready:self.status='En attente des fenêtres KWin…'
    def check(self):
        if not self.enabled or self.proc:return
        def checked(ok,out):
            if not ok or out.strip()!='b true':
                self.ready=False;self.obs=[];self.status='KWin déconnecté · nouvelle tentative'
                self.token=uuid.uuid4().hex
                try:self.script.write_text(SCRIPT.replace('__SERVICE__',json.dumps(self.conn.baseService())).replace('__TOKEN__',json.dumps(self.token)),encoding='utf-8')
                except OSError:return
                self.started=time.monotonic();self.load()
            elif not self.ready and time.monotonic()-self.started>12:self.status='KWin chargé, aucun retour · mode prudent'
        self.call('isScriptLoaded',['s',SCRIPT_NAME],checked)
    def stop(self):
        self.enabled=False;self.generation+=1;self.ready=False;self.obs=[];self.watch.stop()
        if self.proc and self.proc.state()!=QProcess.ProcessState.NotRunning:self.proc.kill()
        if self.conn:
            try:self.conn.unregisterObject(PATH)
            except Exception:pass
            # Asynchronous unload of our own runtime script only.
            QProcess.startDetached('busctl',['--user','--timeout=2s','call','org.kde.KWin','/Scripting','org.kde.kwin.Scripting','unloadScript','s',SCRIPT_NAME])
        self.conn=None;self.status='Désactivé'
