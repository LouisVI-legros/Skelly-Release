import unittest
from core import Session

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.sent=[]; self.events=[]
        self.s=Session(self.sent.append,lambda k,v:self.events.append((k,v)), "/tmp/skelly-test")
    def reply(self,r=None,e=None):
        msg=self.sent[-1]
        self.s.receive({"id":msg["id"], "result":r,"error":e})
    def ready(self):
        self.s.initialize()
        self.reply({})
    def account(self,type="chatgpt"):
        self.reply({"account":{"type":type}})
    def turn(self,thread=None):
        self.ready()
        self.assertTrue(self.s.submit("Bonjour","Skelly",thread))
        self.assertEqual(self.sent[-1]["method"],"account/read")
        self.account()
        self.assertEqual(self.sent[-1]["method"],"thread/resume" if thread else "thread/start")
        self.assertEqual(self.sent[-1]["params"]["sandbox"],"read-only")
        self.reply({"thread":{"id":"t"}})
        self.assertEqual(self.sent[-1]["method"],"turn/start")
        self.reply({"turn":{"id":"a"}})
    def test_idle_no_calls(self):
        self.assertEqual(self.sent,[])
        self.ready()
        self.assertEqual([x["method"] for x in self.sent],["initialize","initialized"])
    def test_catalog_metadata_only(self):
        self.ready()
        got=[]
        self.s.list_models(lambda m,e:got.append((m,e)))
        self.account()
        self.assertEqual(self.sent[-1]["method"],"model/list")
        self.reply({"data":[{"model":"test-a","displayName":"Test A"},{"model":"hidden","hidden":True}],"nextCursor":"page2"})
        self.assertEqual(self.sent[-1]["params"]["cursor"],"page2")
        self.reply({"data":[{"model":"test-b","displayName":"Test B"}],"nextCursor":None})
        self.assertEqual([m["model"] for m in got[0][0]],["test-a","test-b"])
        self.assertNotIn("turn/start",[m["method"] for m in self.sent])
    def test_catalog_api_denied(self):
        self.ready()
        got=[]
        self.s.list_models(lambda m,e:got.append((m,e)))
        self.account("apiKey")
        self.assertTrue(got[0][1])
        self.assertNotIn("model/list",[m["method"] for m in self.sent])
    def test_selected_model_and_effort(self):
        self.ready()
        self.s.submit("Bonjour","Skelly","t","test-a","low")
        self.account()
        self.assertEqual(self.sent[-1]["params"]["model"],"test-a")
        self.reply({"thread":{"id":"t"}})
        self.assertEqual(self.sent[-1]["params"]["model"],"test-a")
        self.assertEqual(self.sent[-1]["params"]["effort"],"low")
        self.assertEqual(self.sent[-1]["method"],"turn/start")
    def test_api_denied(self):
        self.ready(); self.s.submit("Bonjour","Skelly")
        self.account("apiKey")
        self.assertFalse(self.s.busy)
        self.assertNotIn("turn/start",[x["method"] for x in self.sent])
    def test_missing_account(self):
        self.ready(); self.s.submit("Bonjour","Skelly")
        self.reply({"account":None})
        self.assertFalse(self.s.busy)
    def test_login(self):
        self.ready(); self.s.login(); self.reply({"account":None})
        self.assertEqual(self.sent[-1]["params"],{"type":"chatgpt"})
        self.reply({"type":"chatgpt","authUrl":"https://example.invalid","loginId":"one"})
        self.assertIn(("login_url","https://example.invalid"),self.events)
        self.assertNotIn("turn/start",[x["method"] for x in self.sent])
    def test_stream(self):
        self.turn()
        self.assertFalse(self.s.submit("duplicate","Skelly"))
        for chunk in ("Bon","jour"):
            self.s.receive({"method":"item/agentMessage/delta","params":{"threadId":"t","itemId":"i","delta":chunk}})
        self.s.receive({"method":"turn/completed","params":{"threadId":"t","turn":{"status":"completed"}}})
        self.assertIn(("done",{"text":"Bonjour","error":None}),self.events)
        self.assertEqual(sum(m.get("method")=="turn/start" for m in self.sent),1)
    def test_resume_cancel(self):
        self.turn("t"); self.s.interrupt()
        self.assertEqual(self.sent[-1]["method"],"turn/interrupt")
        self.assertEqual(self.sent[-1]["params"],{"threadId":"t","turnId":"a"})
    def test_approval_denied(self):
        self.ready()
        self.s.receive({"id":99,"method":"item/commandExecution/requestApproval","params":{}})
        self.assertIn("error",self.sent[-1])
    def test_attachment_user_input(self):
        self.ready()
        self.s.submit("Analyse","Skelly",extra_inputs=[{"type":"localImage","path":"/tmp/chosen.png"}])
        self.account()
        self.reply({"thread":{"id":"t"}})
        self.assertEqual(self.sent[-1]["method"],"turn/start")
        self.assertEqual(self.sent[-1]["params"]["input"][1],{"type":"localImage","path":"/tmp/chosen.png"})
    def test_ephemeral_thread_no_resume(self):
        self.ready()
        self.s.submit("Salut","Skelly",ephemeral=True)
        self.account()
        self.assertEqual(self.sent[-1]["method"],"thread/start")
        self.assertIs(self.sent[-1]["params"]["ephemeral"],True)
        self.reply({"thread":{"id":"ephemeral-1"}})
        self.assertEqual(self.sent[-1]["method"],"turn/start")
        self.reply({"turn":{"id":"a"}})
        self.s.finish()
        self.s.submit("Encore","Skelly","ephemeral-1",ephemeral=True)
        self.account()
        self.assertEqual(self.sent[-1]["method"],"turn/start")
        self.assertEqual(self.sent[-1]["params"]["threadId"],"ephemeral-1")
    def test_ephemeral_lost_session(self):
        self.ready()
        self.s.submit("Salut","Skelly","lost",ephemeral=True)
        self.account()
        self.assertFalse(self.s.busy)
        self.assertNotIn("turn/start",[m["method"] for m in self.sent])
    def test_no_retry(self):
        self.ready(); self.s.submit("Bonjour","Skelly"); self.account()
        self.reply({"thread":{"id":"t"}}); self.reply(e={"message":"quota"})
        self.assertFalse(self.s.busy)
        self.assertEqual(sum(m.get("method")=="turn/start" for m in self.sent),1)

if __name__=="__main__":unittest.main()
