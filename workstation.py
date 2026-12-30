from PyQt6.QtWidgets import *
from PyQt6.QtCore import QProcess,QStandardPaths,Qt
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtCore import QUrl
from pathlib import Path
import tempfile,subprocess,shlex,shutil,os,re
GROUPS={
'Bureau':['Ouvrir une application','Fermer une fenêtre','Organiser une fenêtre','Volume','Luminosité','Wi-Fi','Bluetooth','Rechercher un fichier'],
'Fichiers':['Métadonnées','Conversion','Fusion PDF','Compression PDF','Renommer en série','Annuler le renommage'],
'Système':['Diagnostic Fedora','Installer un paquet']}
def move_batch(pairs):
    if len(set(b for a,b in pairs))!=len(pairs) or any(not a.is_file() or a.is_symlink() or os.path.lexists(b) for a,b in pairs):raise ValueError('Conflit de noms ou fichier indisponible.')
    done=[]
    try:
        for a,b in pairs:
            os.link(a,b);done.append((a,b));a.unlink()
    except Exception:
        for a,b in reversed(done):
            if not os.path.lexists(a):os.link(b,a)
            if a.samefile(b):b.unlink()
        raise
class Panel(QDialog):
    def __init__(self,o):
        super().__init__(o.dialog if o.dialog and o.dialog.isVisible() else o)
        self.o=o;self.resize(620,450);self.setWindowTitle('Skelly · Ordinateur et fichiers')
        l=QVBoxLayout(self);tabs=QTabWidget();l.addWidget(tabs)
        for group,actions in GROUPS.items():
            w=QWidget();g=QGridLayout(w);tabs.addTab(w,group)
            for i,a in enumerate(actions):
                b=QPushButton(a);g.addWidget(b,i//2,i%2);b.clicked.connect(lambda _,k=a:self.choose(k))
        self.output=QPlainTextEdit();self.output.setReadOnly(True);self.output.setPlaceholderText('Les résultats et les commandes apparaîtront ici.');l.addWidget(self.output)
    def ask(self,text):return QMessageBox.question(self,'Vérifier cette action',text)==QMessageBox.StandardButton.Yes
    def run(self,args,confirm=True,timeout=60):
        if not shutil.which(args[0]):raise ValueError('Outil à installer sur Fedora : '+args[0])
        if confirm and not self.ask(shlex.join(args)):raise InterruptedError
        r=subprocess.run(args,capture_output=True,text=True,errors='replace',timeout=timeout)
        if r.returncode:raise ValueError(r.stderr[-1600:] or 'Commande refusée ou indisponible.')
        return r.stdout
    def pick(self,label,items):
        if not items:raise ValueError('Aucun élément disponible.')
        v,ok=QInputDialog.getItem(self,'Skelly',label,items,0,False)
        if not ok:raise InterruptedError
        return v
    def text(self,label):
        v,ok=QInputDialog.getText(self,'Skelly',label)
        if not ok or not v.strip():raise InterruptedError
        return v.strip()
    def choose(self,k):
        try:
            msg=self.action(k);self.output.setPlainText(str(msg or 'Commande transmise.'))
        except InterruptedError:return
        except Exception as e:self.output.setPlainText(str(e))
    def action(self,k):
        if k=='Ouvrir une application':
            from PyQt6.QtCore import QDir
            apps={}
            for root in QStandardPaths.standardLocations(QStandardPaths.StandardLocation.ApplicationsLocation):
                for f in Path(root).glob('*.desktop'):
                    s=f.read_text(errors='replace');m=re.search('^Name=(.*)$',s,re.M)
                    if m and 'NoDisplay=true' not in s and 'Hidden=true' not in s:apps[m[1]+' · '+f.stem]=f.stem
            name=apps[self.pick('Application',sorted(apps))]
            if self.ask('gtk-launch '+name):subprocess.Popen(['gtk-launch',name])
            return
        if k in ('Fermer une fenêtre','Organiser une fenêtre'):
            wins=self.run(['wmctrl','-l'],False).splitlines()
            wid=self.pick('Fenêtres visibles par X11',wins).split()[0]
            args=['wmctrl','-i','-r',wid]
            if k.startswith('Fermer'):return self.run(['wmctrl','-i','-c',wid])
            side=self.pick('Disposition',['Gauche','Droite','Maximiser'])
            if side=='Maximiser':return self.run(args+['-b','add,maximized_vert,maximized_horz'])
            g=self.screen().availableGeometry()
            return self.run(args+['-e',f'0,{g.left()+(g.width()//2 if side=="Droite" else 0)},{g.top()},{g.width()//2},{g.height()}'])
        if k in ('Volume','Luminosité'):
            v,ok=QInputDialog.getInt(self,k,'Pourcentage',50,0 if k=='Volume' else 5,100)
            if ok:return self.run((['wpctl','set-volume','@DEFAULT_AUDIO_SINK@'] if k=='Volume' else ['brightnessctl','set'])+[str(v)+'%'])
            raise InterruptedError
        if k in ('Wi-Fi','Bluetooth'):
            v=self.pick('État',['on','off'])
            return self.run((['nmcli','radio','wifi'] if k=='Wi-Fi' else ['bluetoothctl','power'])+[v])
        if k=='Rechercher un fichier':
            folder=QFileDialog.getExistingDirectory(self,'Dossier de recherche',str(Path.home()))
            if not folder:return
            words=self.text('Mots du nom, dans le désordre').casefold().split();matches=[]
            for base,dirs,files in os.walk(folder):
                dirs[:]=[d for d in dirs if not d.startswith('.')]
                matches.extend(str(Path(base)/f) for f in files if all(w in f.casefold() for w in words))
                if len(matches)>=200:break
            file=self.pick('Résultats · ouvrir le dossier',matches[:200]);QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(file).parent)));return file
        if k=='Diagnostic Fedora':
            return '\n'.join(self.run(cmd,False) for cmd in [['uname','-sr'],['free','-h'],['df','-h','/'],['systemctl','--failed','--no-pager']])
        if k=='Installer un paquet':
            if self.o.settings.get('offline'):raise ValueError('Désactive le mode hors ligne pour installer des paquets.')
            name=self.text('Nom exact du paquet Fedora')
            if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._+-]*',name):raise ValueError('Nom incorrect.')
            if self.ask('Ouvrir Konsole pour vérifier puis installer via sudo dnf install '+name):subprocess.Popen(['konsole','--hold','-e','sudo','dnf','install',name])
            return
        if k=='Annuler le renommage':
            if not getattr(self.o,'undo_names',[]):raise ValueError('Aucun renommage à annuler pendant cette session.')
            if self.ask('Restaurer les derniers noms ?'):
                move_batch(self.o.undo_names);self.o.undo_names=[]
            return
        paths=QFileDialog.getOpenFileNames(self,k)[0] if k in ('Renommer en série','Fusion PDF') else [QFileDialog.getOpenFileName(self,k)[0]]
        if not paths or not paths[0]:raise InterruptedError
        files=list(map(Path,paths));f=files[0]
        if k=='Renommer en série':
            prefix=self.text('Préfixe')
            if '/' in prefix or prefix.startswith('.'):raise ValueError('Préfixe invalide.')
            pairs=[(a,a.with_name(prefix+f'-{i:03d}'+a.suffix)) for i,a in enumerate(files,1)]
            if self.ask('\n'.join(str(a)+' → '+b.name for a,b in pairs)):
                move_batch(pairs);self.o.undo_names=[(b,a) for a,b in pairs[::-1]]
            return
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'resultat.pdf';report=''
            if k=='Métadonnées':
                src=Path(tmp)/('document'+f.suffix);shutil.copyfile(f,src)
                if shutil.which('exiftool') and f.suffix.lower() in ('.jpg','.jpeg','.webp','.png') and self.pick("Nettoyage",["Copie PNG sans métadonnées source","Choisir les champs avec ExifTool"]) .startswith('Choisir'):
                    tags=['GPS:all','Author','Artist','Copyright','Comment','Description','DateTimeOriginal','Make','Model','Software','SerialNumber','Creator']
                    before=self.run(['exiftool','-a','-G1','-s',str(src)],False)
                    d=QDialog(self);d.setWindowTitle('Champs à retirer de la copie');l=QVBoxLayout(d)
                    box=QPlainTextEdit(before);box.setReadOnly(True);l.addWidget(box)
                    choices=[QCheckBox(t) for t in tags]
                    for c in choices:l.addWidget(c)
                    b=QPushButton('Préparer la copie');b.clicked.connect(d.accept);l.addWidget(b);d.resize(520,590)
                    if not d.exec():raise InterruptedError
                    flags=['-'+c.text()+'=' for c in choices if c.isChecked()]
                    if not flags:raise InterruptedError
                    self.run(['exiftool','-overwrite_original',*flags,str(src)])
                    out=src;report=self.run(['exiftool','-a','-G1','-s',str(out)],False)
                elif f.suffix.lower() in ('.png','.jpg','.jpeg','.webp'):
                    from PyQt6.QtGui import QImageReader,QImage,QPainter
                    reader=QImageReader(str(src));reader.setAutoTransform(True)
                    if reader.supportsAnimation():raise ValueError('Utilise une image fixe.')
                    tags=reader.textKeys()
                    if not self.ask('Champs texte visibles par Qt · '+(', '.join(tags) or 'aucun')+'\nCréer une copie PNG des pixels sans reprendre les champs EXIF, GPS ou texte ? Le profil colorimétrique pourra changer.'):raise InterruptedError
                    img=reader.read()
                    if img.isNull():raise ValueError('Image illisible.')
                    out=Path(tmp)/'copie.png'
                    clean=QImage(img.size(),QImage.Format.Format_ARGB32);clean.fill(0)
                    painter=QPainter(clean);painter.drawImage(0,0,img);painter.end()
                    if not clean.save(str(out)):raise ValueError('Erreur de sauvegarde.')
                    report='Champs texte restants (Qt) · '+(', '.join(QImageReader(str(out)).textKeys()) or 'aucun')
                else:
                    before=self.run(['mat2','--show',str(src)],False)
                    if not self.ask(before[:2600]+'\nNettoyer les métadonnées prises en charge sur une copie ? La mise en page, les signatures ou les champs interactifs peuvent changer.'):raise InterruptedError
                    self.run(['mat2',str(src)]);out=src.with_name('document.cleaned'+src.suffix)
                    report=self.run(['mat2','--show',str(out)],False)
            elif k=='Conversion':
                fmt=self.pick('Format de sortie',['pdf','docx','odt','xlsx','csv','pptx'])
                self.run(['libreoffice','-env:UserInstallation='+Path(tmp,'profil').as_uri(),'--headless','--convert-to',fmt,'--outdir',tmp,str(f)])
                out=Path(tmp)/(f.stem+'.'+fmt)
            elif k=='Fusion PDF':self.run(['pdfunite',*paths,str(out)])
            elif k=='Compression PDF':self.run(['gs','-dSAFER','-sDEVICE=pdfwrite','-dPDFSETTINGS=/ebook','-dBATCH','-dNOPAUSE','-sOutputFile='+str(out),str(f)])
            if not out.is_file() or not out.stat().st_size:raise ValueError('Conversion non prise en charge.')
            dest=f.with_name(f.stem+'-Skelly'+out.suffix)
            with out.open('rb') as src,dest.open('xb') as dst:shutil.copyfileobj(src,dst)
            return 'Copie créée · '+str(dest)+'\n'+report
def desktop(o):Panel(o).exec()
