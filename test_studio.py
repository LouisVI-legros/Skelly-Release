from pathlib import Path
import tempfile,unittest,os
from unittest.mock import patch
import vault,companion,workstation
from history_store import HistoryStore
from PyQt6.QtWidgets import QApplication,QFileDialog
from PyQt6.QtGui import QImage,QImageReader
from core import atomic_json
class Studio(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);vault.key=None
 def tearDown(self):
    vault.key=None;self.tmp.cleanup()
 def test_protect(self):
    h=HistoryStore(self.root);r=h.active();r['messages']=[{'role':'user','text':'Confidentiel'}];h.save(r);h.archive(r)
    vault.unlock(self.root,'test-password1');self.assertNotIn('Confidentiel',h.current.read_text())
    self.assertEqual(len(h.archives('confid')),1);vault.key=None
    with self.assertRaises(Exception):vault.unlock(self.root,'wrong')
    vault.unlock(self.root,'test-password1');self.assertEqual(h.active(),r)
 def test_tamper(self):
    vault.unlock(self.root,'test-password1');p=self.root/'item';vault.atomic_json(p,{'x':1})
    atomic_json(p,{'sealed':'abcd'})
    with self.assertRaises(Exception):vault.read_json(p,None)
 def test_limits(self):
    self.assertIn('75 %',companion.limits({'rateLimits':{'primary':{'usedPercent':25,'windowDurationMins':300}}}))
 def test_rename(self):
    a=self.root/'a';b=self.root/'b';a.write_text('a')
    workstation.move_batch([(a,b)]);workstation.move_batch([(b,a)]);self.assertEqual(a.read_text(),'a')
    b.write_text('b')
    with self.assertRaises(ValueError):workstation.move_batch([(a,b)])
 def test_copy(self):
    app=QApplication.instance() or QApplication([])
    img=QImage(30,40,QImage.Format.Format_RGB32);img.fill(100);img.setText('Author','test')
    f=self.root/'a.png';img.save(str(f));original=f.read_bytes()
    class Dummy:
        def ask(self,x):return True
    with patch.object(QFileDialog,'getOpenFileName',return_value=(str(f),'')):
        workstation.Panel.action(Dummy(),'Métadonnées')
    self.assertEqual(original,f.read_bytes());self.assertNotIn('Author',QImageReader(str(self.root/'a-Skelly.png')).textKeys())
