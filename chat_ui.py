"""Skelly's independent, lightweight message view and conversation palette."""
from datetime import datetime
from PyQt6.QtCore import Qt,QTimer
from PyQt6.QtGui import QFontMetrics,QPalette
from PyQt6.QtWidgets import (QApplication,QWidget,QFrame,QLabel,QHBoxLayout,QVBoxLayout,
                             QScrollArea,QToolButton,QSizePolicy)

THEMES={
    "violet":dict(bg="#17171d",surface="#25252d",border="#363541",text="#f3f1f5",muted="#aaa5b7",user="#514365",assistant="#292932",user_name="#dbc8f1",assistant_name="#c9a8eb",accent="#776294",hover="#3b3546",online="#83be9b"),
    "noir":dict(bg="#111214",surface="#1c1e22",border="#34363d",text="#f0f1f4",muted="#a7aab2",user="#344653",assistant="#25272c",user_name="#c0deec",assistant_name="#e0e0e5",accent="#465f72",hover="#31343b",online="#83be9b"),
    "beige":dict(bg="#f4efe7",surface="#fffaf4",border="#d9cec0",text="#332924",muted="#73675e",user="#e2d4eb",assistant="#eadfd1",user_name="#664a83",assistant_name="#7a5035",accent="#765e92",hover="#ddd0e1",online="#387854"),
}
THEME_LABELS={"violet":"Violet sombre","noir":"Noir","beige":"Beige","system":"Couleurs de KDE"}

def palette_for(name):
    if name!="system":return THEMES.get(name,THEMES["violet"]).copy()
    p=QApplication.palette()
    def col(role):return p.color(role).name()
    bg=col(QPalette.ColorRole.Window);base=col(QPalette.ColorRole.Base)
    dark=p.color(QPalette.ColorRole.Window).lightness()<128
    fallback=THEMES["noir" if dark else "beige"].copy()
    fallback.update(bg=bg,surface=base,text=col(QPalette.ColorRole.WindowText),border=col(QPalette.ColorRole.Mid),
                    user=col(QPalette.ColorRole.AlternateBase),assistant=base,accent=col(QPalette.ColorRole.Highlight),
                    user_name=col(QPalette.ColorRole.WindowText),assistant_name=col(QPalette.ColorRole.WindowText))
    return fallback

def message_key(message):
    return (str(message.get("role","assistant")),str(message.get("text","")),str(message.get("time","")))

def time_label(value):
    if not value:return ""
    try:return datetime.fromisoformat(value).astimezone().strftime("%H:%M")
    except (ValueError,TypeError):return ""

def style_dialog(dialog,theme):
    c=palette_for(theme)
    dialog.setStyleSheet(f"""
        QDialog#SkellyChat {{background:{c['bg']};color:{c['text']};}}
        QDialog#SkellyChat QLabel {{color:{c['text']};background:transparent;}}
        QLabel#ChatName {{font-size:20px;font-weight:650;}}
        QLabel#ChatMuted {{color:{c['muted']};font-size:11px;}}
        QFrame#ChatDivider {{background:{c['border']};border:0;max-height:1px;}}
        QFrame#ChatComposer {{background:{c['surface']};border:1px solid {c['border']};border-radius:16px;}}
        QPlainTextEdit#ChatInput {{background:transparent;color:{c['text']};border:0;padding:4px;selection-background-color:{c['accent']};font-size:14px;}}
        QDialog#SkellyChat QPushButton, QDialog#SkellyChat QToolButton {{background:transparent;color:{c['text']};border:1px solid transparent;border-radius:10px;padding:7px 9px;}}
        QDialog#SkellyChat QPushButton:hover, QDialog#SkellyChat QToolButton:hover {{background:{c['hover']};}}
        QDialog#SkellyChat QPushButton:disabled {{color:{c['muted']};}}
        QPushButton#ChatSend {{background:{c['accent']};color:white;border:0;border-radius:17px;font-size:19px;font-weight:bold;padding:3px;}}
        QPushButton#ChatSend:disabled {{background:{c['border']};color:{c['muted']};}}
        QScrollArea#ChatScroll, QWidget#ChatContent {{background:{c['bg']};border:0;}}
        QLineEdit#HistorySearch, QListWidget#HistoryList, QListWidget#AttachmentList {{background:{c['surface']};color:{c['text']};border:1px solid {c['border']};border-radius:8px;padding:4px;}}
        QListWidget#HistoryList::item,QListWidget#AttachmentList::item {{padding:5px;border-radius:5px;}}
        QListWidget#HistoryList::item:selected,QListWidget#AttachmentList::item:selected {{background:{c['accent']};color:white;}}
        QScrollBar:vertical {{background:transparent;width:8px;margin:2px;}}
        QScrollBar::handle:vertical {{background:{c['border']};min-height:30px;border-radius:3px;}}
        QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
        QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
    """)
    return c

class Bubble(QFrame):
    def __init__(self,role,text,stamp,theme,parent=None,live=False):
        super().__init__(parent)
        self.role=role;self.value=text;self.stamp=stamp;self.live=live;self.theme=theme
        self.setObjectName("SkellyMessageBubble")
        self.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Preferred)
        outer=QVBoxLayout(self);outer.setContentsMargins(13,10,13,9);outer.setSpacing(5)
        head=QHBoxLayout();head.setContentsMargins(0,0,0,0);head.setSpacing(6)
        self.name=QLabel("Toi" if role=="user" else "Skelly");head.addWidget(self.name)
        head.addStretch(1)
        self.time=QLabel(time_label(stamp));self.time.setVisible(bool(self.time.text()));head.addWidget(self.time)
        if role!="user" and not live:
            self.copy=QToolButton();self.copy.setText("⧉");self.copy.setToolTip("Copier cette réponse");self.copy.setAccessibleName("Copier la réponse")
            self.copy.clicked.connect(self.copy_text);head.addWidget(self.copy)
        outer.addLayout(head)
        self.body=QLabel(text);self.body.setTextFormat(Qt.TextFormat.PlainText);self.body.setWordWrap(True)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse|Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.body.setMinimumWidth(0);self.body.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        outer.addWidget(self.body)
        self.apply_theme(theme)
    def copy_text(self):
        QApplication.clipboard().setText(self.value)
        self.copy.setText("✓")
        self.copy.setToolTip("Réponse copiée")
    def apply_theme(self,theme):
        self.theme=theme;c=palette_for(theme);user=self.role=="user"
        bg=c["user" if user else "assistant"];name=c["user_name" if user else "assistant_name"]
        self.setStyleSheet(f"QFrame#SkellyMessageBubble {{background:{bg};border:0;border-radius:15px;}} QLabel {{background:transparent;color:{c['text']};}}")
        self.name.setStyleSheet(f"color:{name};font-weight:650;font-size:12px;")
        self.time.setStyleSheet(f"color:{c['muted']};font-size:10px;")
        self.body.setStyleSheet(f"color:{c['text']};font-size:14px;")
        if hasattr(self,"copy"):self.copy.setStyleSheet(f"color:{c['muted']};padding:0 3px;border:0;")
    def update_text(self,text):
        if text!=self.value:
            self.value=text;self.body.setText(text)
    def fit_width(self,available):
        cap=max(120,int(available*.84))
        fm=QFontMetrics(self.body.font())
        longest=max((fm.horizontalAdvance(line) for line in self.value.splitlines()),default=0)
        minimum=125 if self.role=="user" else 152
        width=min(cap,max(minimum,min(longest,cap)+32))
        if self.width()!=width:self.setFixedWidth(width)

class ChatTranscript(QScrollArea):
    def __init__(self,theme):
        super().__init__()
        self.theme=theme;self.keys=[];self.rows=[];self.live_row=None;self.live_text=""
        self.setObjectName("ChatScroll");self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.content=QWidget();self.content.setObjectName("ChatContent")
        self.stack=QVBoxLayout(self.content);self.stack.setContentsMargins(2,8,2,8);self.stack.setSpacing(12)
        self.stack.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setWidget(self.content)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"rows"):self.fit()
    def fit(self):
        width=max(150,self.viewport().width()-12)
        for row,bubble in self.rows:
            bubble.fit_width(width)
        if self.live_row:self.live_row[1].fit_width(width)
    def make_row(self,key,live=False):
        role,text,stamp=key
        row=QWidget(self.content);layout=QHBoxLayout(row);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        bubble=Bubble(role,text,stamp,self.theme,row,live)
        if not live and hasattr(self,"owner"):
            import companion
            i=len(self.rows);btn=QToolButton();btn.setText(self.owner.messages[i].get("emoji","")+"  ⋯");btn.setToolTip("Répondre, réagir ou voir les images")
            btn.clicked.connect(lambda:companion.menu_message(self.owner,i,btn));bubble.layout().itemAt(0).layout().addWidget(btn)
        if role=="user":
            layout.addStretch(1);layout.addWidget(bubble)
        else:
            layout.addWidget(bubble);layout.addStretch(1)
        self.stack.addWidget(row)
        bubble.fit_width(max(150,self.viewport().width()-12))
        return row,bubble
    def remove_live(self):
        if self.live_row:
            row,_=self.live_row;self.stack.removeWidget(row);row.hide();row.deleteLater();self.live_row=None
        self.live_text=""
    def clear_rows(self):
        self.remove_live()
        for row,_ in self.rows:self.stack.removeWidget(row);row.hide();row.deleteLater()
        self.rows=[];self.keys=[]
    def update_messages(self,messages,live="",waiting=False):
        new=[message_key(m) for m in messages]
        bar=self.verticalScrollBar();follow=bar.maximum()-bar.value()<35
        previous=bar.value()
        dirty=False
        if new[:len(self.keys)]!=self.keys:
            self.clear_rows();dirty=True;follow=True
        if len(new)>len(self.keys):
            self.remove_live()
            for item in new[len(self.keys):]:
                self.rows.append(self.make_row(item))
            self.keys=new;dirty=True
        text=live or ("Skelly réfléchit…" if waiting else "")
        if text:
            if not self.live_row:
                self.live_row=self.make_row(("assistant",text,""),True);dirty=True
            elif text!=self.live_text:
                self.live_row[1].update_text(text);self.live_row[1].fit_width(max(150,self.viewport().width()-12));dirty=True
            self.live_text=text
        elif self.live_row:self.remove_live();dirty=True
        if dirty:
            QTimer.singleShot(0,lambda:bar.setValue(bar.maximum() if follow else min(previous,bar.maximum())))
    def change_theme(self,theme):
        self.theme=theme
        for _,bubble in self.rows:bubble.apply_theme(theme)
        if self.live_row:self.live_row[1].apply_theme(theme)
