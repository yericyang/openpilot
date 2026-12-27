"""RC4 offline candidate. Consumes recordings only. No device I/O or CAN sender."""
from pathlib import Path
from unittest.mock import patch
import sys

from opendbc.car.honda import hondacan
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.carstate import CarState
from opendbc.car.honda.values import CAR, HondaFlags as F, HondaSafetyFlags as S
from opendbc.can.packer import CANPacker
from openpilot.tools.lib.logreader import _LogFileReader

TARGET = CAR.HONDA_ODYSSEY_TWN
PT = {0x158: 8, 0x17c: 8, 0x1b0: 7, 0x223: 6}
CAM = {0x194: 4, 0x1fa: 8}
DBC = 'honda_odyssey_twn_2018_generated'


def evidence(candidate, fp, brakes):
  # Never infer the layout from the badge or just the absence of 0x184.
  if candidate != TARGET or 0x184 in fp[0] or 0x30c in fp[2]:
    return False
  if not PT.items() <= fp[0].items() or not CAM.items() <= fp[2].items():
    return False
  values = set()
  count = 0
  for d in brakes:
    if len(d) != 8 or (sum((v >> 4) + (v & 15) for v in d) + 1 + 15 + 10) % 16 != 8:
      return False
    if int.from_bytes(d[:2], 'big') >> 6 or d[1] & 1:
      return False
    hybrid = int.from_bytes(d[6:], 'big') >> 6
    if d[2] & 1 and d[1] & 8 and not d[3] & 32 and hybrid:
      count += 1
      values.add(hybrid)
  return count >= 10 and len(values) >= 3


def candidate_params(fp, brakes, model):
  if not evidence(model, fp, brakes):
    raise ValueError('insufficient or conflicting evidence for the RC4 profile')
  cp = CarInterface.get_params(model, fp, [], False, False, False)
  if (cp.flags != int(F.NIDEC | F.NIDEC_ALT_SCM_MESSAGES | F.NIDEC_NO_ACC_HUD)
      or len(cp.safetyConfigs) != 1 or str(cp.safetyConfigs[0].safetyModel) != 'hondaNidec'
      or cp.safetyConfigs[0].safetyParam != int(S.NIDEC_ALT | S.NIDEC_NO_ACC_HUD)
      or not cp.openpilotLongitudinalControl):
    raise ValueError('unexpected base configuration')
  cp.flags |= int(F.HYBRID | F.HYBRID_ALT_BRAKEHOLD)
  cp.safetyConfigs[0].safetyParam |= int(S.NIDEC_HYBRID)
  return cp


class RC4ReplayState(CarState):
  def __init__(self, cp):
    super().__init__(cp)
    # This trace carries both fault bits on STANDSTILL, no HYBRID_BRAKE_ERROR.
    self.brake_error_msg = 'STANDSTILL'


def check(fp, brakes, model):
  base = CarInterface.get_params(model, fp, [], False, False, False)
  cp = candidate_params(fp, brakes, model)
  assert (base.flags, cp.flags, cp.safetyConfigs[0].safetyParam) == (32848, 51280, 292)
  with patch('opendbc.car.honda.carstate.Params') as params:
    params.return_value.get.return_value = None
    state = RC4ReplayState(cp)
    assert state.brake_error_msg == 'STANDSTILL'
    assert state.brakehold_msg == 'BRAKE_HOLD_HYBRID_ALT'
    assert not params.return_value.put.called
  for b, addr in [(0, x) for x in PT] + [(2, x) for x in CAM]:
    bad = {k: dict(v) for k, v in fp.items()}
    del bad[b][addr]
    assert not evidence(model, bad, brakes)
  assert not evidence(model, fp, [])
  assert not evidence(model, fp, brakes + [bytes(8)])
  assert not evidence(CAR.HONDA_CIVIC, fp, brakes)
  for b, addr in [(0, 0x184), (2, 0x30c)]:
    bad = {k: dict(v) for k, v in fp.items()}
    bad[b][addr] = 8
    assert not evidence(model, bad, brakes)
  before, after = hondacan.CanBus(base), hondacan.CanBus(cp)
  old, new = CANPacker(DBC), CANPacker(DBC)
  for active in (False, True):
    for torque in range(-256, 257):
      assert (hondacan.create_steering_control(old, before, torque, active, False)
              == hondacan.create_steering_control(new, after, torque, active, False))
  for demand in range(256):
    for packer, bus, profile, hybrid in ((old, before, base, False), (new, after, cp, True)):
      addr, data, src = hondacan.create_brake_command(packer, bus, demand, demand > 0, True, False, False, profile, {})
      assert (addr, src) == (506, 0)
      pair = (int.from_bytes(data[:2], 'big') >> 6, int.from_bytes(data[6:], 'big') >> 6)
      assert pair == ((0, demand) if hybrid else (demand, 0))
      assert bool(data[2] & 1) == bool(demand)
      assert bool(data[1] & 8) == bool(demand and hybrid)
      assert not data[3] & 32
  print('PASS: layout, fault/hold selectors, 11 rejection cases, 1026 steering comparisons, 256 demand pairs')


def replay(path, expect_unknown=False):
  fp = {i: {} for i in range(8)}
  brakes = []
  model = None
  for m in _LogFileReader(str(path)):
    if m.which() == 'carParams':
      model = m.carParams.carFingerprint
    if m.which() == 'can':
      for c in m.can:
        if c.src not in fp:
          continue
        if fp[c.src].setdefault(c.address, len(c.dat)) != len(c.dat):
          raise ValueError('conflicting sizes')
        if c.src == 2 and c.address == 506:
          brakes.append(bytes(c.dat))
  print('camera-side samples', len(brakes), 'evidence', evidence(model, fp, brakes))
  if expect_unknown:
    assert model == TARGET and len(brakes) >= 100
    assert all(not (d[2] & 1) for d in brakes)
    assert not evidence(model, fp, brakes)
    print('PASS: no OEM braking sample, profile withheld')
    return
  check(fp, brakes, model)


if __name__ == '__main__':
  if not __debug__ or len(sys.argv) < 2:
    raise SystemExit('Use normal Python with a local rlog.zst file')
  args = sys.argv[1:]
  expect_unknown = args[0] == '--expect-unknown'
  if expect_unknown:
    args = args[1:]
    if not args:
      raise SystemExit('missing negative recording')
  for name in args:
    f = Path(name)
    if not f.is_file() or f.name != 'rlog.zst':
      raise ValueError('expected local rlog.zst')
    replay(f, expect_unknown)
