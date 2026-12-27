import unittest
from stop_audit import audit, classify_layout


class AuditTests(unittest.TestCase):
  def setUp(self):
    self.s = [dict(t=i/100, speed=1 if 20 <= i < 50 else 0, pedal=False,
                   gas=False, acc=True, valid=True, still=bool(i % 2), hold=False)
              for i in range(121)]
    self.r = [(i/100, 0, 1 if i < 50 else 2, 1) for i in range(0, 121, 2)]

  def test_phases(self):
    result = audit(self.s, self.r)
    self.assertEqual(result["observed_stop_s"], .5)
    self.assertEqual(result["standstill_edges"], 70)
    self.assertEqual(result["hybrid_at_last_moving_sample"], 1)
    self.assertEqual(result["hybrid_peak_while_stationary"], 2)
    self.assertFalse(result["active_hold_flag_seen"])

  def test_layout_conflict_and_absence(self):
    for rows, expected in [([], "unknown"), ([(0, 0, 1)], "unknown"),
                           ([(0, 1, 1)], "hybrid-field"), ([(1, 0, 1)], "standard-field"),
                           ([(1, 0, 1), (0, 1, 1)], "conflict"), ([(1, 1, 1)], "conflict")]:
      self.assertEqual(classify_layout(rows), expected)

  def test_reject(self):
    for key, value in [("pedal", True), ("acc", False), ("valid", False)]:
      s = [dict(r) for r in self.s]
      s[40][key] = value
      with self.assertRaises(ValueError):
        audit(s, self.r)
    for s, r in [(self.s[:80], self.r), (self.s[50:], self.r), (self.s[:45], self.r),
                 (self.s[:22] + self.s[40:], self.r), (self.s, self.r[15:]),
                 (self.s, self.r[:18] + self.r[28:])]:
      with self.assertRaises(ValueError):
        audit(s, r)


if __name__ == "__main__":
  unittest.main()
