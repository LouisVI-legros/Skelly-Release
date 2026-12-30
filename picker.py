from PyQt6.QtWidgets import QSlider,QLabel
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter,QColor
class Rail(QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setFixedSize(176,28);self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Niveau de raisonnement");self.setPageStep(1)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        from PyQt6.QtGui import QLinearGradient
        span=self.width()-26;step=span/max(1,self.maximum());x=13+round(step*self.value())
        p.setPen(Qt.PenStyle.NoPen)
        if not self.isEnabled():p.setOpacity(.55)
        p.setBrush(QColor('#55576a'));p.drawRoundedRect(4,5,self.width()-8,18,9,9)
        blue=QLinearGradient(4,0,self.width()-4,0)
        blue.setColorAt(0,QColor('#0087ff'));blue.setColorAt(1,QColor('#17b5fe'))
        p.setBrush(blue);p.drawRoundedRect(4,5,x+5,18,9,9)
        for i in range(self.maximum()+1):
            p.setBrush(QColor(255,255,255,130 if i<self.value() else 92))
            p.drawEllipse(11+round(i*step),12,4,4)
        p.setBrush(QColor(0,0,0,50));p.drawEllipse(x-11,4,22,22)
        p.setBrush(QColor('white'));p.drawEllipse(x-10,4,20,20)
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush);p.setPen(QColor('#52bdff'));p.drawEllipse(x-12,2,24,24)
    def point(self,e):
        self.setValue(round((e.position().x()-13)*self.maximum()/(self.width()-26)))
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.LeftButton:self.setSliderDown(True);self.point(e)
    def mouseMoveEvent(self,e):
        if self.isSliderDown():self.point(e)
    def mouseReleaseEvent(self,e):
        if self.isSliderDown():self.point(e);self.setSliderDown(False)
    def wheelEvent(self,e):e.ignore()
from PyQt6.QtWidgets import QPushButton,QHBoxLayout,QMenu
from PyQt6.QtCore import QTimer
from pathlib import Path
LABELS={'minimal':'Minimal','low':'Faible','medium':'Moyen','high':'Élevé','xhigh':'Très élevé','none':'Sans raisonnement','max':'Maximum'}
def efforts(item):
    return [v['reasoningEffort'] for v in item.get('supportedReasoningEfforts') or [] if v.get('reasoningEffort')]
class Picker:
    def __init__(self,o,layout):
        self.o=o;self.loading=False;self.serial=0
        row=QHBoxLayout();row.setSpacing(3);row.addStretch()
        for name,title in [('model','Modèle Codex')]:
            b=QPushButton();b.setAutoDefault(False);b.setToolTip(title);b.setAccessibleName(title)
            b.setStyleSheet('QPushButton{font-size:12px;padding:3px 11px;}')
            menu=QMenu(b);menu.aboutToShow.connect(lambda k=name:self.fill(k))
            b.setMenu(menu);row.addWidget(b);setattr(self,name,b)
        self.effort=Rail();self.caption=QLabel();self.caption.setObjectName("ChatMuted");self.caption.setMinimumWidth(68)
        self.options=[]
        row.addWidget(self.effort);row.addSpacing(4);row.addWidget(self.caption)
        self.effort.valueChanged.connect(self.preview);self.effort.sliderReleased.connect(self.commit)
        row.addStretch();layout.addLayout(row)
    def preview(self,i):
        if i>=len(self.options):return
        v=self.options[i];label=LABELS.get(v,v)
        self.caption.setText(label);self.effort.setAccessibleDescription(label)
        if not self.effort.isSliderDown():self.commit()
    def commit(self):
        if self.options:self.choose(self.item,self.options[self.effort.value()])
    def refresh(self):
        o=self.o;s=o.settings;local=s.get('offline')
        if not o.connected or local:
            self.loading=False;self.serial+=1;o.model_catalog=[]
        selected=s.get('model','')
        self.item=next((x for x in o.model_catalog if x['model']==selected or (not selected and x.get('isDefault'))),{})
        self.model.setText('Local · '+Path(s.get('gguf','')).name if local else self.item.get('displayName') or s.get('model_name') or selected or 'Modèle Codex')
        self.model.setEnabled(not local and not o.busy and not o.logging_out)
        value=s.get('effort') or ''
        order=['none','minimal','low','medium','high','xhigh','max']
        if self.effort.isSliderDown() and self.model.isEnabled():return
        self.options=sorted(dict.fromkeys(efforts(self.item)),key=lambda v:order.index(v) if v in order else 99)
        self.effort.setVisible(len(self.options)>1 and not local);self.caption.setVisible(bool(self.options) and not local)
        self.effort.setEnabled(self.model.isEnabled())
        if self.options:
            if value not in self.options:value=self.item.get('defaultReasoningEffort')
            if value not in self.options:value=self.options[0]
            self.effort.blockSignals(True);self.effort.setRange(0,len(self.options)-1);self.effort.setValue(self.options.index(value));self.effort.blockSignals(False)
            self.caption.setText(LABELS.get(value,value));self.effort.setToolTip('Glisse ou clique pour changer le raisonnement')
    def fetch(self):
        o=self.o
        if self.loading or o.settings.get('offline') or o.logging_out:return
        self.serial+=1;ticket=self.serial;self.loading=True
        def done(items,error):
            if ticket!=self.serial:return
            self.loading=False
            if error or not items:o.notice(error or "Aucun modèle disponible.")
            elif o.connected:o.model_catalog=items
            self.refresh()
        def start():o.transport.session.list_models(done)
        o.transport.begin(start)
        QTimer.singleShot(12000,lambda:done([],"Catalogue indisponible. Réessaie depuis le sélecteur.") if self.loading and ticket==self.serial else None)
    def choose(self,item,value):
        o=self.o
        if o.busy or not o.connected or o.logging_out:return
        allowed=efforts(item)
        if value not in allowed:
            value=item.get('defaultReasoningEffort') or ''
            if value not in allowed:value=''
        old=o.settings.copy()
        o.settings.update(model=item['model'],model_name=item.get('displayName') or item['model'],effort=value)
        try:o.save()
        except OSError as exc:o.settings=old;o.notice(str(exc))
        o.refresh()
    def fill(self,key):
        o=self.o;m=getattr(self,key).menu();m.clear()
        if key=='model':
            for item in o.model_catalog:
                a=m.addAction(item.get('displayName') or item['model'])
                a.setCheckable(True);a.setChecked(self.item==item)
                a.triggered.connect(lambda _,x=item:self.choose(x,o.settings.get('effort')))
            if o.model_catalog:m.addSeparator()
            if o.connected:
                a=m.addAction('Chargement…' if self.loading else 'Actualiser les modèles',self.fetch);a.setEnabled(not self.loading)
            else:m.addAction('Se connecter à ChatGPT',o.login)
