"""Small, subscription-only Codex app-server client. Transport supplied by UI."""
import json
from pathlib import Path
import tempfile
import os

DEFAULT_PERSONA = "You are a helpful, concise desktop assistant. Reply in the user's language. Do not invent facts. Respect user privacy."

def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".skelly-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default

class Session:
    def __init__(self, send, event, workspace):
        self.send, self.event = send, event
        self.workspace = str(workspace)
        self.seq = 0
        self.pending = {}
        self.ready = False
        self.account = None
        self.thread = None
        self.turn = None
        self.busy = False
        self.cancelled = False
        self.intent = None
        self.parts = {}

    def request(self, method, params, callback):
        self.seq += 1
        self.pending[self.seq] = callback
        self.send({"id": self.seq, "method": method, "params": params})

    def initialize(self):
        def done(result, error):
            if error:
                self.fail(error)
                return
            self.ready = True
            self.send({"method": "initialized"})
            self.event("ready", None)
        self.request("initialize", {"clientInfo": {"name": "skelly", "title": "Skelly", "version": "1.0.0"}, "capabilities": {"experimentalApi": False}}, done)

    def verify(self, callback=None):
        def checked(result, error):
            self.account = (result or {}).get("account") if not error else None
            self.event("account", self.account)
            if callback:
                callback(bool(self.account and self.account.get("type") == "chatgpt"))
        self.request("account/read", {"refreshToken": False}, checked)

    def login(self):
        def start(ok):
            if ok:
                return
            def done(result, error):
                if error:
                    self.fail(error)
                elif result and result.get("type") == "chatgpt":
                    self.event("login_url", result.get("authUrl"))
                else:
                    self.fail("Connexion ChatGPT indisponible.")
            self.request("account/login/start", {"type": "chatgpt"}, done)
        self.verify(start)

    def list_models(self, callback):
        """Read the advertised model catalog; never start a model turn."""
        models, cursors = [], set()
        def checked(ok):
            if not ok:
                return callback([], "Connecte ton compte ChatGPT depuis la conversation.")
            fetch(None)
        def fetch(cursor):
            params = {"includeHidden": False, "modelProvider": "openai", "limit": 100}
            if cursor:
                params["cursor"] = cursor
            def received(result, error):
                if error:
                    return callback([], str(error))
                result = result or {}
                models.extend(m for m in result.get("data", []) if m.get("model") and not m.get("hidden"))
                nxt = result.get("nextCursor")
                if nxt and nxt not in cursors:
                    cursors.add(nxt)
                    return fetch(nxt)
                callback(models, None)
            self.request("model/list", params, received)
        self.verify(checked)

    def submit(self, prompt, personality, thread_id=None, model=None, effort=None, extra_inputs=None, ephemeral=False):
        if not self.ready or self.busy or not prompt.strip():
            return False
        self.busy = True
        self.cancelled = False
        self.turn = None
        self.parts = {}
        self.event("busy", True)
        def checked(ok):
            if self.cancelled:
                return self.finish("Annulé.")
            if not ok:
                return self.finish("Connecte ton compte ChatGPT avant d'envoyer un message. Aucun message envoyé.")
            params = {"cwd": self.workspace, "developerInstructions": personality,
                      "approvalPolicy": "never", "sandbox": "read-only", "modelProvider": "openai"}
            if model:
                params["model"] = model
            method = "thread/start"
            if ephemeral:
                if not thread_id:params["ephemeral"] = True
                elif self.thread!=thread_id:
                    return self.finish("La session temporaire n'est plus active. Démarre une nouvelle conversation temporaire.")
            elif thread_id:
                method = "thread/resume"
                params["threadId"] = thread_id
            def opened(result, error):
                if error:
                    return self.finish(str(error))
                self.thread = (result or {}).get("thread", {}).get("id")
                if not self.thread:
                    return self.finish("Identifiant de conversation manquant.")
                self.event("thread", self.thread)
                if self.cancelled:
                    return self.finish("Annulé.")
                def started(result, error):
                    if error and self.busy:
                        return self.finish(str(error))
                    if self.busy and result:
                        self.turn = result.get("turn", {}).get("id") or self.turn
                        if self.cancelled:
                            self.interrupt()
                turn_params = {"threadId": self.thread, "input": [{"type": "text", "text": prompt, "text_elements": []}]+list(extra_inputs or [])}
                if model:
                    turn_params["model"] = model
                if effort:
                    turn_params["effort"] = effort
                self.request("turn/start", turn_params, started)
            if ephemeral and thread_id:
                # The ephemeral thread lives only in this app-server session.
                opened({"thread":{"id":thread_id}},None)
            else:
                self.request(method, params, opened)
        self.verify(checked)
        return True

    def interrupt(self):
        if not self.busy:
            return
        self.cancelled = True
        if self.turn and self.thread:
            self.request("turn/interrupt", {"threadId": self.thread, "turnId": self.turn}, lambda r,e: self.event("notice", str(e)) if e else None)

    def fail(self, error):
        self.event("notice", str(error))

    def finish(self, error=None):
        if not self.busy:
            return
        self.busy = False
        self.turn = None
        self.event("done", {"text": "\n\n".join(self.parts.values()), "error": error})
        self.event("busy", False)

    def receive(self, msg):
        if "id" in msg and "method" not in msg:
            callback = self.pending.pop(msg["id"], None)
            if callback:
                callback(msg.get("result"), msg.get("error"))
            return
        method = msg.get("method")
        p = msg.get("params") or {}
        if "id" in msg:
            # No automatic approval, tool execution, or permission escalation.
            self.send({"id": msg["id"], "error": {"code": -32601, "message": "Skelly does not grant server requests."}})
            return
        if method == "account/login/completed":
            self.verify()
            if not p.get("success"):
                self.fail(p.get("error") or "Connexion interrompue.")
        elif method == "account/updated":
            self.verify()
        if not self.busy or not self.thread or p.get("threadId") != self.thread:
            return
        if method == "turn/started":
            self.turn = p.get("turn", {}).get("id")
            if self.cancelled:
                self.interrupt()
        elif method == "item/agentMessage/delta":
            key = p.get("itemId", "answer")
            self.parts[key] = self.parts.get(key, "") + p.get("delta", "")
            self.event("delta", "\n\n".join(self.parts.values()))
        elif method == "item/completed":
            item = p.get("item", {})
            if item.get("type") == "agentMessage":
                self.parts[item.get("id", "answer")] = item.get("text", "")
                self.event("delta", "\n\n".join(self.parts.values()))
        elif method == "turn/completed":
            turn = p.get("turn", {})
            status = turn.get("status")
            error = turn.get("error")
            self.finish(None if status == "completed" else (str(error) if error else "Interrompu ou non terminé."))
