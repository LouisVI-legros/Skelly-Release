import os,json,datetime,tempfile,shutil,subprocess
from pathlib import Path
from PyQt6.QtWidgets import *
from PyQt6.QtCore import *
from PyQt6.QtGui import *
import vault
from core import DEFAULT_PERSONA
from control_ui import memory_dialog
from chat_ui import THEME_LABELS

def limits(result):
    rows=[]
    for field in ('primary','secondary'):
        v=(result.get('rateLimits') or {}).get(field) or {}
        if 'usedPercent' not in v:continue
        minutes=v.get('windowDurationMins') or 0
        name={300:'5 h',10080:'Semaine'}.get(minutes,str(minutes)+' min' if minutes else field)
        stamp=datetime.datetime.fromtimestamp(v['resetsAt']).strftime('%d/%m à %Hh%M') if v.get('resetsAt') else 'inconnu'
        rows.append(f"{name} · {100-v['usedPercent']} % restants · renouvellement {stamp}")
    return '\n'.join(rows) or 'Quota indisponible'
def quota(o):
    def done(r,e):
        import gauges
        o.meters_data=[]
        try:o.quota=limits(r or {});o.meters_data=gauges.parse(r or {})
        except Exception:o.quota='Quota indisponible'
        o.refresh()
    o.transport.begin(lambda:o.transport.session.request('account/rateLimits/read',{},done))
def journal(o):
    if o.temporary:return
    d=QDialog(o.dialog);d.setWindowTitle('Envois demandés à Codex · hors conversations temporaires')
    layout=QVBoxLayout(d);view=QPlainTextEdit();view.setReadOnly(True);layout.addWidget(view)
    records=[o.history]+[r for _,r in o.history_store.archives()]
    events=[m for r in records for m in r['messages'] if 'sent' in m]
    view.setPlainText('\n\n'.join(m['time']+' · Codex\n'+m['sent'] for m in sorted(events,key=lambda m:m['time'],reverse=True)) or 'Aucun envoi enregistré depuis la mise à jour.')
    d.resize(620,520);d.exec()
def offline(o):
    if o.busy or o.dictation.busy or o.temporary:
        o.notice('Termine la discussion temporaire ou la tâche en cours.');return
    if not o.settings.get('offline'):
        path,_=QFileDialog.getOpenFileName(o.dialog,'Choisir un modèle local pour llama-cli','','Modèle GGUF (*.gguf)')
        if not path:return
        if not shutil.which('llama-cli'):
            QMessageBox.warning(o.dialog,'Moteur manquant','Installe llama-cli puis réessaie.');return
        o.settings['gguf']=path
    if not o.can_change_chat():return
    old=o.history["id"];o.new_chat()
    if o.history["id"]==old:return
    o.transport.stop();o.connected=False
    o.settings['offline']=not o.settings.get('offline');o.save();o.refresh()
def local(o,payload,display):
    path=o.settings.get('gguf','')
    if not shutil.which('llama-cli') or not Path(path).is_file():o.notice('Modèle GGUF ou llama-cli absent.');return
    ctx='\n'.join(m['role']+' : '+m['text'] for m in o.messages[-8:])[-4000:]
    prompt=o.settings.get('personality',DEFAULT_PERSONA)+'\n'+ctx+'\nUtilisateur : '+payload+'\nSkelly :'
    if len(prompt)>11000:o.notice('Texte trop long pour le mode local.');return
    p=QProcess(o);o.local_process=p
    o.busy=True;o.messages.append(dict(role='user',text=display,local=True));o.input.clear();o.attachments.clear();o.save_history();o.refresh()
    def finish(*args):
        if o.local_process is not p:return
        o.local_process=None;o.busy=False
        answer=bytes(p.readAllStandardOutput()).decode(errors='replace').strip()
        if answer:o.messages.append(dict(role='assistant',text=answer,local=True))
        o.notice('Réponse locale' if answer else 'Moteur local arrêté ou incompatible. '+bytes(p.readAllStandardError()).decode(errors='replace')[-250:])
        o.save_history();o.refresh();p.deleteLater()
    p.finished.connect(finish);p.errorOccurred.connect(lambda e:finish() if e==QProcess.ProcessError.FailedToStart else None)
    fd=tempfile.NamedTemporaryFile(dir=o.captures.name,delete=False)
    fd.write(prompt.encode());fd.close()
    def clean(*_):Path(fd.name).unlink(missing_ok=True)
    p.finished.connect(clean);p.errorOccurred.connect(clean)
    p.start('llama-cli',['-m',path,'--offline','--no-display-prompt','-no-cnv','-n','512','-c','4096','-f',fd.name])
def configure(o,m,data):
    from workstation import desktop
    m.addAction('Afficher la mascotte',o.show_mascot)
    m.addAction('Paramètres de Skelly',o.preferences)
    theme=m.addMenu('Apparence')
    for key,label in THEME_LABELS.items():theme.addAction(label,lambda _,k=key:o.set_chat_theme(k))
    m.addSeparator()
    account=m.addMenu('Compte et modèle')
    auth=account.addAction('Se connecter',o.account_button)
    account.addAction('Actualiser le quota',lambda:quota(o))
    mode=account.addAction('Revenir à Codex' if o.settings.get('offline') else 'Choisir un modèle local GGUF…',lambda:offline(o))
    def update():
        auth.setText('Se déconnecter' if o.connected else 'Se connecter')
        mode.setText('Revenir à Codex' if o.settings.get('offline') else 'Choisir un modèle local GGUF…')
        for a in account.actions()[:2]:a.setEnabled(not o.settings.get('offline'))
    account.aboutToShow.connect(update)
    private=m.addMenu('Confidentialité')
    tmp=private.addAction('Conversation temporaire',o.toggle_temporary)
    private.aboutToShow.connect(lambda:tmp.setText('Quitter le mode temporaire' if o.temporary else 'Conversation temporaire'))
    private.addAction('Mémoire permanente',lambda:memory_dialog(o))
    private.addAction('Chiffrer les conversations…',lambda:vault.prompt(data,True))
    j=private.addAction('Journal des envois',lambda:journal(o))
    private.aboutToShow.connect(lambda:j.setEnabled(not o.temporary))
    m.addAction('Ordinateur et fichiers…',lambda:desktop(o))
    m.addSeparator();m.addAction('Ressources',o.resources);m.addAction('Mises à jour',o.install_update)
    return tmp
def preview(o,path):
    pic=QPixmap(path)
    if pic.isNull():o.notice('Image déplacée ou indisponible.');return
    d=QDialog(o.dialog);d.setWindowTitle(Path(path).name+' · fichier actuel')
    layout=QVBoxLayout(d);v=QLabel();layout.addWidget(v)
    v.setPixmap(pic.scaled(780,530,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));d.exec()
def menu_message(o,i,button):
    m=o.messages[i];menu=QMenu(button)
    def quote():
        if o.busy:return
        o.reply=m['text'][:600];o.quote_btn.setText('↩ '+o.reply.replace('\n',' ')[:42]+'    ×');o.quote_btn.show();o.input.setFocus()
    menu.addAction('Répondre',quote)
    def react(emoji):
        m['emoji']=emoji;o.save_history();button.setText(emoji+'  ⋯')
    for emoji in ['👍','❤️','😂','😮','😢','👎','']:menu.addAction(emoji or 'Retirer la réaction',lambda _,e=emoji:react(e))
    for path in m.get('images',[]):menu.addAction('Voir '+Path(path).name,lambda _,p=path:preview(o,p))
    menu.exec(button.mapToGlobal(QPoint(0,button.height())))
def annotate(o,path):
    src=QPixmap(path)
    if src.isNull():o.notice('Image illisible');return
    d=QDialog(o.dialog);d.setWindowTitle('Trace un cercle autour de la zone à expliquer')
    class Canvas(QLabel):
        def mousePressEvent(self,e):self.start=e.pos();self.box=QRect()
        def mouseMoveEvent(self,e):
            if hasattr(self,'start'):self.box=QRect(self.start,e.pos()).normalized();self.update()
        def paintEvent(self,e):
            super().paintEvent(e)
            if hasattr(self,'box'):
                p=QPainter(self);p.setPen(QPen(QColor('#ff3656'),3));p.drawEllipse(self.box);p.end()
    c=Canvas();small=src.scaled(820,500,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)
    c.setPixmap(small);c.setFixedSize(small.size());layout=QVBoxLayout(d);layout.addWidget(c)
    b=QPushButton('Joindre cette image');layout.addWidget(b);b.clicked.connect(d.accept)
    if not d.exec():return
    if hasattr(c,'box'):
        p=QPainter(src);p.scale(src.width()/small.width(),src.height()/small.height());p.setPen(QPen(QColor('#ff3656'),3));p.drawEllipse(c.box);p.end()
    out=tempfile.NamedTemporaryFile(dir=o.captures.name,suffix='.png',delete=False);out.close()
    if src.save(out.name):o.attachments.add([out.name])
def capture(o):
    name=str(Path(o.captures.name)/('zone-'+str(time_ns())+'.png'))
    def done():
        o.dialog.show()
        if Path(name).exists():annotate(o,name)
        else:o.notice('Sélection annulée ou Spectacle indisponible.')
    p=QProcess(o);p.finished.connect(lambda *_:done());p.errorOccurred.connect(lambda e:done() if e==QProcess.ProcessError.FailedToStart else None)
    o.dialog.hide();QTimer.singleShot(300,lambda:p.start('spectacle',['-b','-r','-n','-o',name]))
from time import time_ns
def ocr(o):
    path,_=QFileDialog.getOpenFileName(o.dialog,'Lire une image','','Images (*.png *.jpg *.jpeg *.webp *.tiff)')
    if not path:return
    rid=o.history['id'];p=QProcess(o)
    def finish(*_):
        if rid!=o.history['id']:return
        txt=bytes(p.readAllStandardOutput()).decode(errors='replace').strip()
        if txt:o.input.insertPlainText(txt)
        else:o.notice('Vérifie tesseract et les langues fra et eng.')
    p.finished.connect(finish);p.errorOccurred.connect(lambda _:o.notice('Tesseract indisponible.'));p.start('tesseract',[path,'stdout','-l','fra+eng'])
