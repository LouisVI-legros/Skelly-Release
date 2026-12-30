"""Management tools for Skelly. No background model calls."""
from pathlib import Path
import subprocess
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPlainTextEdit,QCheckBox,
                            QPushButton,QMessageBox,QFileDialog)
from personal import LIMIT
from update_logic import inspect_package,apply_package

def memory_dialog(owner):
    d=QDialog(owner.dialog or owner,Qt.WindowType.Window);d.setWindowTitle("Mémoire permanente de Skelly");d.resize(510,450)
    layout=QVBoxLayout(d)
    desc=QLabel("Tu contrôles ce que Skelly retient. Les informations sont stockées sur ton PC et ajoutées uniquement aux messages normaux envoyés à Codex. Elles peuvent augmenter légèrement le quota utilisé.")
    desc.setWordWrap(True);layout.addWidget(desc)
    enabled=QCheckBox("Utiliser la mémoire dans les conversations normales");enabled.setChecked(owner.settings.get("memory_enabled",False));layout.addWidget(enabled)
    editor=QPlainTextEdit(owner.memory.get());editor.setPlaceholderText("Example: I prefer concise answers.");layout.addWidget(editor,1)
    count=QLabel();layout.addWidget(count)
    buttons=QHBoxLayout();clear=QPushButton("Effacer le contenu");save=QPushButton("Enregistrer");buttons.addWidget(clear);buttons.addStretch();buttons.addWidget(save);layout.addLayout(buttons)
    def update():
        n=len(editor.toPlainText());count.setText(f"{n} / {LIMIT:,} caractères");save.setEnabled(n<=LIMIT)
    clear.clicked.connect(editor.clear);editor.textChanged.connect(update);update()
    def apply():
        try:
            owner.memory.set(editor.toPlainText())
            owner.settings["memory_enabled"]=enabled.isChecked();owner.save();d.accept()
        except (ValueError,OSError) as exc:QMessageBox.warning(d,"Mémoire",str(exc))
    save.clicked.connect(apply);d.exec()

def choose_update(owner,base,data):
    if owner.busy or owner.dictation.busy or owner.temporary:
        QMessageBox.information(owner.dialog or owner,"Mise à jour","Termine la tâche ou quitte le mode temporaire avant d'installer.");return
    path,_=QFileDialog.getOpenFileName(owner.dialog or owner,"Installer un paquet Skelly",str(Path.home()),"Mises à jour Skelly (*.zip)")
    if not path:return
    try:info=inspect_package(path,base)
    except Exception as exc:QMessageBox.warning(owner.dialog or owner,"Paquet non accepté",str(exc));return
    question=f"{info['name']} {info['version']}\n{len(info['files'])} fichier(s) vérifié(s).\n\nInstalle uniquement les paquets provenant d'une source de confiance. Skelly redémarrera après l'installation."
    if QMessageBox.question(owner.dialog or owner,"Installer la mise à jour ?",question)!=QMessageBox.StandardButton.Yes:return
    if not owner.can_change_chat():return
    try:
        owner.save_history()
        apply_package(path,base,data/"update-backups")
    except Exception as exc:QMessageBox.warning(owner.dialog or owner,"Erreur de mise à jour",str(exc));return
    # A separate launcher waits on the single-instance lock before starting.
    try:
        subprocess.Popen([str(Path.home()/".local/bin/skelly"),"--restart-wait"],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except OSError:
        QMessageBox.information(owner.dialog or owner,"Mise à jour installée","Relance Skelly manuellement depuis le menu KDE.")
    owner.quit()
