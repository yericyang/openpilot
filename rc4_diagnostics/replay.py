"""Offline recorder smoke test. Mocks all publishers, params and socket inputs."""
import sys
import runpy
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from openpilot.tools.lib.logreader import _LogFileReader

def check(root, log):
  cfg = runpy.run_path(str(root/'system/manager/process_config.py'))
  assert not any(cfg['managed_processes'][n].enabled for n in cfg['disabled_in_recorder'])
  assert cfg['managed_processes']['loggerd'].enabled
  runpy.run_path(str(root/'selfdrive/selfdrived/events.py'))
  r = runpy.run_path(str(root/'selfdrive/car/card.py'))
  cls = r['Car']
  sent = Counter()
  valid = Counter()
  def capture(service, msg):
    assert service in ('carParams','carState','carOutput','radarTracks')
    sent[service] += 1
    valid[service] += int(msg.valid)
    if service == 'carParams':
      cp = msg.carParams
      assert cp.passive and cp.dashcamOnly and not cp.openpilotLongitudinalControl
      assert str(cp.safetyConfigs[0].safetyModel) == 'silent'
    elif service == 'carOutput':
      assert not msg.carOutput.actuatorsOutput.brake and not msg.carOutput.actuatorsOutput.accel
    msg.to_bytes()
  with patch.dict(cls.__init__.__globals__, Params=lambda: FakeParams()), \
       patch('opendbc.car.honda.carstate.Params', FakeParams), \
       patch.object(r['messaging'],'PubMaster') as pub, patch.object(r['messaging'],'sub_sock'), \
       patch.object(r['messaging'],'drain_sock_raw') as drain:
    pub.return_value.send.side_effect = capture
    reader = cls()
    assert reader.CI.CC is None
    for m in _LogFileReader(str(log)):
      if m.which() == 'can':
        drain.return_value = [m.as_builder().to_bytes()]
        reader.step()
        drain.reset_mock()
        pub.return_value.send.reset_mock()
    print('published', sent, 'valid', valid)
    assert valid['carParams'] and valid['carState'] and valid['radarTracks']

class FakeParams:
  def put(self, key, value, **kw):
    assert key in ('CarParams','CarParamsPersistent')
  def get(self, *args, **kwargs):
    return None

if __name__ == '__main__':
  check(Path(sys.argv[1]), Path(sys.argv[2]))
