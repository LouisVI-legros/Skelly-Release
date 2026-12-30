import unittest,json,random
from pathlib import Path
from smart_logic import *

class SmartTests(unittest.TestCase):
    def setUp(self):
        self.screen=Rect(0,0,1920,1040)
        self.r=Rect(1660,780,192,208)
    def test_free_screen_stays(self):
        self.assertEqual(best_position(self.screen,self.r,[],(30,30)),self.r)
    def test_escape_active_window(self):
        obs=[Obstacle(Rect(900,0,1020,1040),True)]
        goal=best_position(self.screen,self.r,obs,(1800,800))
        self.assertEqual(coverage(goal,obs),0)
        self.assertLess(risk(goal,obs,(1800,800)),risk(self.r,obs,(1800,800)))
    def test_dock_avoidance(self):
        obs=[Obstacle(Rect(0,950,1920,90),dock=True)]
        self.assertEqual(best_position(self.screen,self.r,obs,(1,1)).overlap(obs[0].rect),0)
    def test_negative_monitor(self):
        s=Rect(-1920,0,1920,1040)
        for r in candidates(s,Rect(-220,900,192,208),[]):self.assertTrue(s.x<=r.x<=s.right-r.w and s.y<=r.y<=s.bottom-r.h)
    def test_hysteresis(self):
        obs=[Obstacle(Rect(0,0,800,400),True)]
        self.assertEqual(best_position(self.screen,self.r,obs,(200,220)),self.r)
    def test_mode(self):
        self.assertEqual(choose_mode(self.r,self.r.at(100,300),[],random.Random(1)),'vol')
        self.assertNotEqual(choose_mode(self.r,self.r.at(100,780),[],random.Random(0),False),'moto')
    def test_moto_full_screen_and_horizontal_only(self):
        obs=[Obstacle(self.screen,True)]
        r=Rect(1780,890,102,111);goal=r.at(20,890)
        self.assertTrue(moto_eligible(r,goal))
        self.assertEqual(choose_mode(r,goal,obs),'moto')
        self.assertNotEqual(choose_mode(r,goal,obs,moto_due=False),'moto')
        self.assertNotEqual(choose_mode(r,goal,obs,allow_moto=False),'moto')
        self.assertFalse(moto_eligible(r,r.at(1740,890)))
        self.assertFalse(moto_eligible(r,r.at(20,100)))
        self.assertEqual(choose_mode(r,r.at(20,100),obs),'vol')
    def test_route(self):
        screen=Rect(0,0,1000,700);start=Rect(20,300,100,100);end=start.at(820,300)
        obs=[Obstacle(Rect(400,200,200,210),True)]
        points=route(start,end,screen,obs)
        self.assertEqual(points[0],start);self.assertEqual(points[-1],end)
        self.assertGreater(len(points),2)
        for i in range(101):
            r=point_on_route(points,i/100)
            self.assertLessEqual(r.overlap(obs[0].rect),start.area//4)
    def test_full_screen_fallback(self):
        r=Rect(750,60,112,122)
        obs=[Obstacle(self.screen,True)]
        goal=placement(self.screen,r,obs,(900,70))
        self.assertGreater(goal.y,850)
        self.assertGreater(goal.x,1700)
        self.assertEqual(placement(self.screen,goal,obs,(900,70)),goal)
    def test_bottom_cursor_avoidance(self):
        r=Rect(750,60,112,122);obs=[Obstacle(self.screen,True)]
        target=placement(self.screen,r,obs,(1840,970))
        self.assertLess(target.x,150)
    def test_free_space_beats_corner(self):
        obs=[Obstacle(Rect(0,0,1200,1040),True)]
        target=placement(self.screen,Rect(20,40,192,208),obs,(50,50))
        self.assertEqual(coverage(target,obs),0)
    def test_snapshot(self):
        valid=json.dumps({'windows':[[0,0,100,300,1,0,0],[1,1,-1,0,0,0,0],[1,'x',9,9,0,0,0]]})
        self.assertEqual(len(parse_snapshot(valid)),1)
        self.assertTrue(parse_snapshot(valid)[0].active)
        for bad in ('garbage','[]','{"windows":null}','x'*40000):
            with self.assertRaises((ValueError,TypeError)):parse_snapshot(bad)
    def test_43_trajectories(self):
        data=json.loads((Path(__file__).parent/'assets/smart-motion.json').read_text())
        self.assertEqual(len(data['animations']),43)
        from collections import Counter
        self.assertEqual(Counter(a['category'] for a in data['animations']),dict(marche=5,course=5,vol=5,saut=5,levitation=5,atterrissage=5,esquive=5,moto=8))
        for a in data['animations']:
            frames=a['pose_frames'];r=Rect(250,500,192,208);target=r.at(1100,550)
            self.assertEqual(len(frames),16)
            for i in range(121):
                q,idx=trajectory(frames,i/120,r,target,a['category'],self.screen)
                self.assertTrue(self.screen.x<=q.x<=self.screen.right-q.w)
                self.assertTrue(self.screen.y<=q.y<=self.screen.bottom-q.h)
                self.assertTrue(0<=idx<16)
            self.assertEqual(trajectory(frames,0,r,target,a['category'],self.screen)[0],r)
            self.assertEqual(trajectory(frames,1,r,target,a['category'],self.screen)[0],target)
if __name__=='__main__':unittest.main()
