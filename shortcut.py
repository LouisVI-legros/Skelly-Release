"""Single-instance global shortcut bridge; no key monitoring."""
from pathlib import Path
import os
from PyQt6.QtCore import QObject,QTimer
from PyQt6.QtNetwork import QLocalServer,QLocalSocket

def socket_name(data):
    runtime=os.environ.get("XDG_RUNTIME_DIR")
    return str(Path(runtime)/"skelly-control.sock" if runtime else Path(data)/"skelly-control.sock")

def send_toggle(data,show=False,mascot=False):
    sock=QLocalSocket();sock.connectToServer(socket_name(data))
    if not sock.waitForConnected(700):
        try:
            (Path(data)/("mascot.request" if mascot else "show.request" if show else "toggle.request")).touch()
            return True
        except OSError:return False
    sock.write(b"mascot\n" if mascot else b"show\n" if show else b"toggle\n");sock.flush();sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True

class ShortcutServer(QObject):
    def __init__(self,owner,data):
        super().__init__(owner);self.owner=owner
        self.server=QLocalServer(self);self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        name=socket_name(data)
        # Only the process holding the single-instance lock reaches this constructor.
        QLocalServer.removeServer(name)
        self.server.newConnection.connect(self.accept)
        self.server.listen(name)
        # Also service marker requests when a launcher arrives before the socket is ready.
        def check():
            for label,callback in [('show',owner.show_chat),('toggle',owner.toggle_chat),('mascot',owner.show_mascot)]:
                try:(Path(data)/(label+'.request')).unlink()
                except OSError:continue
                callback()
        self.check=QTimer(self);self.check.timeout.connect(check);self.check.start(850)
    def accept(self):
        while self.server.hasPendingConnections():
            sock=self.server.nextPendingConnection()
            buf=bytearray()
            def read(s=sock,b=buf):
                b.extend(bytes(s.readAll()))
                if b==b"show\n":self.owner.show_chat();s.disconnectFromServer()
                elif b==b"toggle\n":
                    self.owner.toggle_chat();s.disconnectFromServer()
                elif b==b"mascot\n":self.owner.show_mascot();s.disconnectFromServer()
                elif len(b)>7:s.disconnectFromServer()
            sock.readyRead.connect(read);sock.disconnected.connect(sock.deleteLater);read()
