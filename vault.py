"""Authenticated local history. Fail closed when the key is unavailable."""
from core import atomic_json as write,read_json as read
from pathlib import Path
import base64,os,json,hashlib
key=None
def derive(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=32768,r=8,p=1,dklen=32,maxmem=128*1024*1024)
def seal(obj,k):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce=os.urandom(12)
    return {'sealed':base64.b64encode(nonce+AESGCM(k).encrypt(nonce,json.dumps(obj,ensure_ascii=False).encode(),b'Skelly1')).decode()}
def unseal(obj,k):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw=base64.b64decode(obj['sealed'])
    return json.loads(AESGCM(k).decrypt(raw[:12],raw[12:],b'Skelly1'))
def atomic_json(path,obj):
    write(path,seal(obj,key) if key else obj)
def read_json(path,default):
    obj=read(path,default)
    if isinstance(obj,dict) and 'sealed' in obj:return unseal(obj,key)
    return obj
def unlock(data,password):
    global key
    marker=data/'vault.json'
    if marker.exists():
        cfg=json.loads(marker.read_text())
        k=derive(password,bytes.fromhex(cfg['salt']))
        if unseal(cfg,k)!='Skelly':raise ValueError()
    else:
        salt=os.urandom(16);k=derive(password,salt)
        write(marker,dict(salt=salt.hex(),**seal('Skelly',k)))
    key=k
    for p in [data/'conversation.json',*(data/'history').glob('*.json')]:
        if not p.exists():continue
        obj=json.loads(p.read_text())
        if 'sealed' in obj:unseal(obj,k)
        else:atomic_json(p,obj)
def prompt(data,create=False):
    from PyQt6.QtWidgets import QInputDialog,QLineEdit,QMessageBox
    if not create and not (data/'vault.json').exists():return True
    if create and key:
        QMessageBox.information(None,'Historique','Le chiffrement est actif.');return True
    while True:
        password,ok=QInputDialog.getText(None,'Historique de Skelly','Mot de passe (12 caractères minimum). Sans lui, aucune récupération possible. Seuls les chats de Skelly sont protégés, hors fichiers, mémoire et données Codex.' if create else 'Déverrouiller les conversations',QLineEdit.EchoMode.Password)
        if not ok:return False
        if create:
            if len(password)<12:continue
            if (password,True)!=QInputDialog.getText(None,'Confirmer','Répète le mot de passe',QLineEdit.EchoMode.Password):continue
        try:unlock(data,password)
        except ImportError:
            QMessageBox.warning(None,'Dépendance requise','Installe python3-cryptography.');return False
        except Exception as e:
            QMessageBox.warning(None,'Historique','Mot de passe incorrect ou fichier illisible. '+str(e))
            if create:return False
            continue
        if create:QMessageBox.information(None,'Historique','Chiffrement activé. Garde ton mot de passe en lieu sûr.')
        return True
