import unittest,tempfile,zipfile
from pathlib import Path
from core import atomic_json
from history_store import HistoryStore,title_for
from attachment_logic import extract,compose,MAX_TEXT
class Tests(unittest.TestCase):
    def test_archive_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            store=HistoryStore(d)
            old={"thread":"one","messages":[{"role":"user","text":"Ancienne demande"}]}
            path=store.archive_dir/"old.json";atomic_json(path,old)
            current=store.active();current["messages"]=[{"role":"user","text":"Courant"}];current["thread"]="two"
            restored=store.switch(current,path)
            self.assertEqual(restored["thread"],"one")
            self.assertFalse(path.exists())
            self.assertEqual(store.active()["messages"],old["messages"])
            archived=store.archives("Courant")
            self.assertEqual(len(archived),1)
            store.rename(archived[0][0],"Mémoires")
            self.assertEqual(title_for(store.archives("Mémoires")[0][1]),"Mémoires")
            store.new(restored)
            self.assertEqual(store.active()["messages"],[])
            self.assertEqual(len(store.archives()),2)
    def test_text_and_image(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"doc.txt";p.write_text("Bonjour le monde")
            f=extract(p);self.assertEqual(f["text"],"Bonjour le monde")
            payload,extra,display=compose("Résume",[f])
            self.assertIn("Bonjour le monde",payload);self.assertNotIn("Bonjour le monde",display)
            image=Path(d)/"image.png";image.write_bytes(b"test image")
            f2=extract(image)
            payload,extra,display=compose("Décris",[f2])
            self.assertEqual(extra,[{"type":"localImage","path":str(image)}])
            self.assertIn("image.png",display)
            p.write_text("x"*(MAX_TEXT+1))
            with self.assertRaises(ValueError):extract(p)
    def test_docx(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"doc.docx"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("word/document.xml",'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Bonjour</w:t></w:r></w:p></w:body></w:document>')
            self.assertEqual(extract(p)["text"],"Bonjour")
if __name__=="__main__":unittest.main()
