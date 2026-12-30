"""Sidebar and attachments UI; no network activity."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PyQt6.QtCore import Qt,QTimer,pyqtSignal
from PyQt6.QtWidgets import (QWidget,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QListWidget,QListWidgetItem,
    QPushButton,QInputDialog,QMessageBox,QFileDialog,QFrame)
from history_store import title_for
from attachment_logic import extract,MAX_FILES,MAX_TOTAL

def local_paths(event):
    return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]

class DropChatDialog(QDialog):
    filesDropped=pyqtSignal(list)
    def __init__(self,*args):
        super().__init__(*args);self.setAcceptDrops(True)
    def dragEnterEvent(self,event):
        if local_paths(event):event.acceptProposedAction()
        else:super().dragEnterEvent(event)
    def dropEvent(self,event):
        paths=local_paths(event)
        if paths:self.filesDropped.emit(paths);event.acceptProposedAction()
        else:super().dropEvent(event)

class HistoryPanel(QWidget):
    def __init__(self,owner,store):
        super().__init__()
        self.owner=owner;self.store=store
        self.setMinimumWidth(178);self.setMaximumWidth(250)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,8,0);layout.setSpacing(5)
        title=QLabel("Conversations");title.setStyleSheet("font-weight:bold;font-size:14px;");layout.addWidget(title)
        self.search=QLineEdit();self.search.setObjectName("HistorySearch");self.search.setPlaceholderText("Rechercher…");layout.addWidget(self.search)
        self.list=QListWidget();self.list.setObjectName("HistoryList");layout.addWidget(self.list,1)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _:self.timer.start(200))
        self.list.itemDoubleClicked.connect(lambda _:self.open_selected())
        row=QHBoxLayout();row.setSpacing(3)
        for label,fn in [("Ouvrir",self.open_selected),("Renommer",self.rename),("Suppr.",self.remove)]:
            b=QPushButton(label);b.setAutoDefault(False);b.clicked.connect(fn);row.addWidget(b)
        layout.addLayout(row)
        self.refresh()
    def refresh(self):
        query=self.search.text().strip().casefold()
        old=self.selected();self.list.clear()
        current=self.owner.history
        if not query or query in title_for(current).casefold() or any(query in str(m.get("text","")).casefold() for m in current.get("messages",[])):
            self.item("",current,True)
        for path,record in self.store.archives(query):self.item(str(path),record,False)
        if old is not None:
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.ItemDataRole.UserRole)==old:self.list.setCurrentRow(i);break
        if self.list.currentRow()<0 and self.list.count():self.list.setCurrentRow(0)
    def item(self,path,record,active):
        date=str(record.get("updated",""))[:10]
        item=QListWidgetItem(("● " if active else "")+title_for(record)+(("\n"+date) if date else ""))
        item.setToolTip(title_for(record))
        item.setData(Qt.ItemDataRole.UserRole,path)
        self.list.addItem(item)
    def selected(self):
        item=self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None
    def open_selected(self):
        path=self.selected()
        if path:self.owner.open_archive(path)
    def rename(self):
        path=self.selected()
        if path is None:return
        record=self.store.read(path) if path else self.owner.history
        if record is None:return
        title,ok=QInputDialog.getText(self,"Renommer","Titre de la conversation",text=title_for(record))
        if not ok or not title.strip():return
        try:
            if path:self.store.rename(path,title)
            else:
                self.owner.history["title"]=title.strip();self.owner.save_history()
            self.refresh()
        except (OSError,ValueError) as exc:QMessageBox.warning(self,"Erreur",str(exc))
    def remove(self):
        path=self.selected()
        if not path:return
        reply=QMessageBox.question(self,"Retirer cette archive ?","Cette opération retire la copie visible dans l'historique de Skelly. Elle ne supprime pas les sessions Codex ni les données chez OpenAI.")
        if reply!=QMessageBox.StandardButton.Yes:return
        try:self.store.remove(path);self.refresh()
        except (OSError,ValueError) as exc:QMessageBox.warning(self,"Erreur",str(exc))

class AttachmentPanel(QWidget):
    changed=pyqtSignal()
    def __init__(self):
        super().__init__()
        self.files=[];self.pending={};self.errors=[]
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="skelly-attachment")
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(3)
        self.list=QListWidget();self.list.setObjectName("AttachmentList");self.list.setMaximumHeight(95);layout.addWidget(self.list)
        row=QHBoxLayout();self.label=QLabel();self.label.setWordWrap(True);row.addWidget(self.label,1)
        remove=QPushButton("Retirer");remove.setAutoDefault(False);remove.clicked.connect(self.remove);row.addWidget(remove)
        layout.addLayout(row)
        self.refresh()
    @property
    def loading(self):return bool(self.pending)
    def choose(self):
        names,_=QFileDialog.getOpenFileNames(self,"Joindre des documents ou images","","Documents et images (*.pdf *.docx *.odt *.txt *.md *.csv *.tsv *.json *.xml *.html *.log *.png *.jpg *.jpeg *.webp);;Tous les fichiers (*)")
        if names:self.add(names)
    def add(self,paths):
        self.errors=[]
        for path in paths:
            p=str(Path(path).absolute())
            if p in self.pending or any(f["path"]==p for f in self.files):continue
            if len(self.files)+len(self.pending)>=MAX_FILES:
                self.errors.append("Maximum 5 fichiers.");break
            self.pending[p]=self.pool.submit(extract,p)
        if self.pending:self.timer.start(120)
        self.refresh()
    def poll(self):
        finished=[(p,f) for p,f in self.pending.items() if f.done()]
        if not finished:return
        for p,future in finished:
            self.pending.pop(p,None)
            try:
                item=future.result()
                if sum(len(x.get("text","")) for x in self.files)+len(item.get("text",""))>MAX_TOTAL:
                    raise ValueError("Limite totale de 100 000 caractères dépassée.")
                self.files.append(item)
            except Exception as exc:self.errors.append(f"{Path(p).name} : {exc}")
        if not self.pending:self.timer.stop()
        self.refresh()
    def refresh(self):
        selected=self.list.currentItem()
        path=selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.list.clear()
        for f in self.files:
            suffix=f"{len(f['text']):,} caractères" if f["kind"]=="text" else f"{f['size']//1024} Ko · image"
            item=QListWidgetItem(f"{f['name']} — {suffix}");item.setData(Qt.ItemDataRole.UserRole,f["path"]);self.list.addItem(item)
        for p in self.pending:
            item=QListWidgetItem(f"{Path(p).name} — lecture locale…");item.setData(Qt.ItemDataRole.UserRole,p);self.list.addItem(item)
        if path:
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.ItemDataRole.UserRole)==path:self.list.setCurrentRow(i);break
        if self.list.currentRow()<0 and self.list.count():self.list.setCurrentRow(0)
        count=sum(len(f.get("text","")) for f in self.files)
        self.label.setText(("Aucun envoi avant Envoyer. "+(f"{count:,} caractères extraits. " if count else "")+" ".join(self.errors)).strip())
        self.setVisible(bool(self.files or self.pending or self.errors));self.changed.emit()
    def remove(self):
        item=self.list.currentItem()
        if not item:self.errors=[];self.refresh();return
        path=item.data(Qt.ItemDataRole.UserRole)
        if path in self.pending:self.pending.pop(path).cancel()
        self.files=[f for f in self.files if f["path"]!=path];self.errors=[];self.refresh()
    def clear(self):
        for f in self.pending.values():f.cancel()
        self.pending={};self.files=[];self.errors=[];self.timer.stop();self.refresh()
    def close_pool(self):
        self.clear();self.pool.shutdown(wait=False,cancel_futures=True)
