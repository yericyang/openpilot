import sys
import unittest
from pathlib import Path
from dataclasses import replace
sys.path.insert(0, str(Path(__file__).resolve().parent))
from replay import Shadow, Frame, arbitrate


def frame(i, **kw):
    f = Frame(i / 50, 5 if i < 20 else 0, 30, True, False, False,
              True, 0, 50 + i % 3, True)
    return replace(f, **kw)


class Tests(unittest.TestCase):
    def test_stopped_at_engagement(self):
        m = Shadow()
        for i in range(80):
            self.assertNotEqual(m.step(frame(i, speed=0)), 'hold_observed')

    def test_handoff(self):
        for kw in [dict(gas=True), dict(brake=True), dict(valid=False), dict(acc=False),
                   dict(standard=1), dict(hybrid=0), dict(request=False), dict(speed=-3)]:
            m = Shadow()
            states = [m.step(frame(i)) for i in range(60)]
            self.assertEqual(states[-1], 'hold_observed')
            self.assertNotIn('hold_observed', states[:45])
            self.assertNotEqual(m.step(frame(60, **kw)), 'hold_observed')
            self.assertNotEqual(m.step(frame(61)), 'hold_observed')

    def test_gap(self):
        m = Shadow()
        for i in range(60):
            m.step(frame(i))
        self.assertEqual(m.step(frame(70)), 'gap')
        self.assertEqual(m.layout(), 'unknown')

    def test_layout(self):
        m = Shadow()
        for i in range(30):
            m.step(frame(i, hybrid=0))
        self.assertEqual(m.layout(), 'unknown')
        m.step(frame(30, standard=1))
        for i in range(31, 70):
            m.step(frame(i))
        self.assertEqual(m.layout(), 'conflict')

    def test_owner_and_limit(self):
        for value in range(256):
            self.assertEqual(arbitrate('braking', 'hybrid', (0, value)), 'oem_only')
        for value in (-1, 256, 320, float('nan')):
            self.assertEqual(arbitrate('braking', 'hybrid', (0, value)), 'reject_range')
        self.assertEqual(arbitrate('braking', 'hybrid', (255, 0)), 'reject_standard_echo')
        self.assertEqual(arbitrate('hold_observed', 'hybrid', None), 'oem_no_resume')
        self.assertEqual(arbitrate('speed_rise', 'unknown', None), 'insufficient_evidence')

    def test_recovery(self):
        for slope, wanted in [(0, 'unresolved_gap'), (.04, 'speed_rise')]:
            m = Shadow()
            for i in range(101):
                s = m.step(frame(i, speed=10+i*slope, hybrid=0, request=False))
            self.assertEqual(s, wanted)
            self.assertEqual(m.step(frame(101, gas=True)), 'override_or_off')


if __name__ == '__main__':
    unittest.main()
