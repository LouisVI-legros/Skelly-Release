import unittest,tempfile
from pathlib import Path
from datetime import datetime
from life_logic import cpu_sample,cpu_percent,battery_state,rps_result,parse_time,due_reminders
class LifeTests(unittest.TestCase):
    def test_cpu(self):
        self.assertAlmostEqual(cpu_percent((10,5),(110,15)),90)
        self.assertIsNone(cpu_percent((10,5),(10,5)))
        self.assertIsNone(cpu_percent(None,(10,5)))
    def test_battery(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);b=root/"BAT0";b.mkdir()
            for name,text in {"type":"Battery","capacity":"9","status":"Discharging"}.items():(b/name).write_text(text)
            self.assertEqual(battery_state(root),(9,"Discharging"))
            (b/"status").write_text("Charging")
            self.assertEqual(battery_state(root),(9,"Charging"))
    def test_games(self):
        self.assertEqual(rps_result("Pierre","Ciseaux"),"Tu gagnes !")
        self.assertEqual(rps_result("Ciseaux","Pierre"),"Skelly gagne !")
        self.assertEqual(rps_result("Feuille","Feuille"),"Égalité !")
    def test_reminder(self):
        now=datetime(2026,12,28,21,15)
        items=[{"id":"abc","time":"21:15","text":"test"}]
        self.assertEqual(due_reminders(items,now,[]),[("2026-12-28/abc","test")])
        self.assertEqual(due_reminders(items,now,["2026-12-28/abc"]),[])
        self.assertEqual(parse_time("07:05"),"07:05")
        with self.assertRaises(ValueError):parse_time("26:00")
if __name__=="__main__":unittest.main()
