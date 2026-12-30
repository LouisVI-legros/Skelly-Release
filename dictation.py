"""Offline, push-to-record dictation. Never sends a chat message."""
import os, signal, shutil, tempfile
from pathlib import Path
from PyQt6.QtCore import QObject,QProcess,QTimer
from PyQt6.QtGui import QTextCursor
from dictation_logic import audio_info,text_from_file

class Dictation(QObject):
    def __init__(self,owner,data):
        super().__init__(owner)
        self.owner=owner;self.data=Path(data)
        self.backend=Path(shutil.which("whisper-cli") or self.data/"voice/whisper.cpp/build/bin/whisper-cli")
        self.model=self.data/"voice/ggml-base.bin"
        self.proc=QProcess(self)
        self.proc.finished.connect(self.finished)
        self.proc.started.connect(self.started)
        self.proc.errorOccurred.connect(self.error)
        self.proc.readyReadStandardOutput.connect(lambda:self.proc.readAllStandardOutput())
        self.proc.readyReadStandardError.connect(self.read_error)
        self.state="idle";self.tmp=None;self.err="";self.button=None;self.label=None
        self.limit=QTimer(self);self.limit.setSingleShot(True);self.limit.timeout.connect(self.stop_recording)
        self.kill_timer=QTimer(self);self.kill_timer.setSingleShot(True);self.kill_timer.timeout.connect(self.force_stop)
        self.transcribe_timeout=QTimer(self);self.transcribe_timeout.setSingleShot(True);self.transcribe_timeout.timeout.connect(self.timeout)
    @property
    def busy(self):return self.state!="idle"
    def bind(self,button,label):
        self.button=button;self.label=label
        self.button.clicked.connect(self.toggle)
        self.ui("Le micro est désactivé.")
    def ui(self,msg):
        if self.button is not None:
            labels={"idle":"🎙 Dicter","starting":"Annuler","recording":"⏹ Arrêter la dictée","stopping":"Arrêt du micro…","transcribing":"Annuler transcription","cancelling":"Annulation…"}
            self.button.setText(labels[self.state])
            self.button.setEnabled(self.state not in ("stopping","cancelling"))
        if self.label is not None:self.label.setText(msg)
        self.owner.refresh()
    def toggle(self):
        if self.state=="idle":self.start()
        elif self.state=="recording":self.stop_recording()
        elif self.state in ("starting","transcribing"):self.cancel()
    def start(self):
        if self.busy or self.owner.busy:return
        recorder=shutil.which("pw-record")
        if not recorder or not self.backend.is_file() or not self.model.is_file():
            self.ui("La dictée locale n'est pas installée. Installe whisper-cli et place un modèle ggml-base.bin dans le dossier voice de l’application.")
            return
        runtime=os.environ.get("XDG_RUNTIME_DIR")
        try:
            self.tmp=tempfile.TemporaryDirectory(prefix="skelly-dictee-",dir=runtime if runtime and os.path.isdir(runtime) else None)
        except OSError as exc:
            self.ui("Impossible de créer le dossier audio temporaire : "+str(exc));return
        self.err="";self.state="starting"
        self.ui("Ouverture du micro…")
        self.proc.start(recorder,["--rate","16000","--channels","1","--format","s16",str(Path(self.tmp.name)/"record.wav")])
    def started(self):
        if self.state=="starting":
            self.state="recording";self.limit.start(120000)
            self.ui("🔴 Micro actif — parle, puis clique sur Arrêter la dictée. Maximum 2 minutes.")
        elif self.state=="transcribing":
            self.transcribe_timeout.start(180000)
    def stop_recording(self):
        if self.state!="recording":return
        self.limit.stop();self.state="stopping"
        self.ui("Arrêt du micro…")
        try:
            # SIGINT lets pw-record close and finalize the WAV header.
            pid=int(self.proc.processId())
            if pid>0:os.kill(pid,signal.SIGINT)
        except (ProcessLookupError,OSError):pass
        self.kill_timer.start(4000)
    def force_stop(self):
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.state="cancelling";self.proc.kill()
    def read_error(self):
        self.err=(self.err+bytes(self.proc.readAllStandardError()).decode("utf-8",errors="replace"))[-1600:]
    def finished(self,code,status):
        self.limit.stop();self.kill_timer.stop();self.transcribe_timeout.stop()
        prior=self.state
        if prior=="stopping":
            if self.tmp is None:return self.reset("Enregistrement interrompu.")
            file=Path(self.tmp.name)/"record.wav"
            try:
                duration,rms=audio_info(file)
                if duration<.32 or rms<25:
                    return self.reset("Je n'ai pas entendu de voix assez nette. Réessaie.")
            except (OSError,ValueError,EOFError) as exc:
                return self.reset("Enregistrement illisible. Vérifie ton micro.")
            self.state="transcribing";self.err=""
            self.ui("Transcription locale en cours… Le micro est fermé.")
            self.proc.start(str(self.backend),["-m",str(self.model),"-f",str(file),"-l","auto","-t","4","-nt","-otxt","-of",str(Path(self.tmp.name)/"transcript")])
        elif prior=="transcribing":
            if code!=0:
                return self.reset("Whisper n'a pas terminé correctement. Réessaie.")
            try:
                text=text_from_file(Path(self.tmp.name)/"transcript.txt")
            except (OSError,UnicodeError):
                return self.reset("Aucun texte n'a été produit.")
            if not text:return self.reset("Aucune parole reconnue.")
            edit=self.owner.input
            cursor=edit.textCursor();cursor.movePosition(QTextCursor.MoveOperation.End)
            current=edit.toPlainText()
            cursor.insertText((" " if current and not current[-1].isspace() else "")+text)
            edit.setTextCursor(cursor)
            self.reset("Dictée terminée — relis ton texte avant de l'envoyer.")
            edit.setFocus()
        elif prior=="cancelling":
            self.reset("Dictée annulée. Le fichier audio temporaire a été supprimé.")
        elif prior!="idle":
            self.reset("Le micro s'est arrêté. Vérifie la source audio dans KDE.")
    def error(self,error):
        if error==QProcess.ProcessError.FailedToStart:
            self.reset("Impossible de démarrer la dictée locale.")
    def timeout(self):
        if self.state=="transcribing":
            self.cancel()
    def cancel(self,*_):
        if self.state=="idle":return
        self.state="cancelling";self.limit.stop();self.transcribe_timeout.stop()
        self.ui("Annulation…")
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.proc.terminate();self.kill_timer.start(1200)
        else:self.reset("Dictée annulée.")
    def reset(self,msg):
        self.limit.stop();self.kill_timer.stop();self.transcribe_timeout.stop()
        if self.tmp is not None:
            try:self.tmp.cleanup()
            except OSError:
                msg+=" Impossible de supprimer certains fichiers temporaires."
            self.tmp=None
        self.state="idle";self.ui(msg)
    def shutdown(self):
        if not self.busy:return
        self.state="cancelling"
        if self.proc.state()!=QProcess.ProcessState.NotRunning:
            self.proc.terminate()
            if not self.proc.waitForFinished(600):
                self.proc.kill();self.proc.waitForFinished(600)
        self.reset("Micro désactivé.")
