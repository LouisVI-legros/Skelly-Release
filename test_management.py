import unittest,tempfile,json
from pathlib import Path
from zipfile import ZipFile
from personal import MemoryStore,memory_command,LIMIT
from update_logic import sha,inspect_package,apply_package,valid_name

class ManagementTests(unittest.TestCase):
    def test_memory(self):
        with tempfile.TemporaryDirectory() as d:
            store=MemoryStore(d)
            store.add("Je préfère Fedora.")
            self.assertIn("Fedora",store.payload("Bonjour"))
            self.assertEqual(store.payload("Bonjour",False),"Bonjour")
            self.assertEqual(memory_command("Souviens-toi que j'aime le thé"),"j'aime le thé")
            with self.assertRaises(ValueError):store.set("a"*(LIMIT+1))
            store.set("");self.assertEqual(store.get(),"")
    def test_update(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);app=root/"app";app.mkdir();old=b"x=1\n";new=b"x=2\n";(app/"skelly.py").write_bytes(old)
            package=root/"valid.zip"
            manifest={"format":"skelly-update-v1","name":"Test","version":"1","base":{"skelly.py":[sha(old),sha(new)]},"files":{"skelly.py":sha(new)}}
            with ZipFile(package,"w") as z:
                z.writestr("skelly-update.json",json.dumps(manifest));z.writestr("payload/skelly.py",new)
            self.assertEqual(inspect_package(package,app)["name"],"Test")
            apply_package(package,app,root/"backups")
            self.assertEqual((app/"skelly.py").read_bytes(),new)
            backup=list((root/"backups").glob("*/skelly.py"));self.assertEqual(backup[0].read_bytes(),old)
    def test_incompatible_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);app=root/"app";app.mkdir();old=b"x=1\n";(app/"skelly.py").write_bytes(old)
            package=root/"bad.zip"
            manifest={"format":"skelly-update-v1","name":"Test","base":{"skelly.py":[sha(old)]},"files":{"skelly.py":sha(b"x=2")}}
            with ZipFile(package,"w") as z:
                z.writestr("skelly-update.json",json.dumps(manifest));z.writestr("payload/skelly.py",b"x=3")
            with self.assertRaises(ValueError):apply_package(package,app,root/"backups")
            self.assertEqual((app/"skelly.py").read_bytes(),old)
            self.assertFalse(valid_name("../skelly.py"));self.assertFalse(valid_name("assets/../../x.py"));self.assertFalse(valid_name("/etc/x.py"))
if __name__=="__main__":unittest.main()
