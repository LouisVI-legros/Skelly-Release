import json,tempfile,unittest
from pathlib import Path
from PIL import Image
from character_pack import import_pack,import_avatar,selected_base
from personal import MemoryStore
from history_store import HistoryStore
BASE=Path(__file__).parent
class CharacterTests(unittest.TestCase):
    def test_assets_and_frames(self):
        manifest=json.loads((BASE/'assets/smart-motion.json').read_text())
        self.assertEqual(len(manifest['animations']),43)
        for a in manifest['animations']:
            with Image.open(BASE/'assets'/('smart-'+a['id']+'.png')) as img:
                self.assertEqual(img.size,(1024,1024))
                self.assertEqual(img.mode,'RGBA')
                for i in range(16):
                    self.assertIsNotNone(img.crop((i%4*256,i//4*256,(i%4+1)*256,(i//4+1)*256)).getbbox())
    def test_empty_profile(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(MemoryStore(d).get(),'')
            self.assertEqual(HistoryStore(d).active()['messages'],[])
    def test_pack_import(self):
        with tempfile.TemporaryDirectory() as d:
            ident=import_pack(BASE,d,BASE)
            path=selected_base({'character_pack':ident},d,BASE)
            self.assertNotEqual(path,BASE)
            self.assertTrue((path/'assets'/'skelly.png').is_file())
            self.assertEqual(selected_base({'character_pack':'../../other'},d,BASE),BASE)
    def test_avatar_import(self):
        with tempfile.TemporaryDirectory() as d:
            ident=import_avatar(BASE/'assets/icon.png',d,BASE)
            self.assertTrue((selected_base({'character_pack':ident},d,BASE)/'assets'/'smart-marche-normale.png').exists())
    def test_reject_invalid_pack(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):import_pack(d,d,BASE)
