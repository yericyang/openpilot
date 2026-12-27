#!/usr/bin/env python3

import openpilot.cereal.messaging as messaging

from opendbc.car.structs import car

from openpilot.common.params import Params
from openpilot.common.realtime import config_realtime_process, Priority, Ratekeeper
from opendbc.car import DT_CTRL, structs
from opendbc.car.honda.interface import CarInterface
from opendbc.car.honda.values import CAR
from opendbc.car.interfaces import CarInterfaceBase, RadarInterfaceBase
from openpilot.selfdrive.pandad import can_capnp_to_list

class RecorderInterface(CarInterface):
  # Only instantiate decoders. Never construct a car controller.
  CarController = staticmethod(lambda *args: None)

  def apply(self, *args, **kwargs):
    raise RuntimeError("RC4 recorder has no actuators")


def recorder_params():
  # Fixed decoder for this RC4. No active fingerprint, VIN or ECU requests.
  fp = {i: {} for i in range(8)}
  cp = RecorderInterface.get_params(CAR.HONDA_ODYSSEY_TWN, fp, [], False, False, False)
  cp.dashcamOnly = True
  cp.passive = True
  cp.openpilotLongitudinalControl = False
  cp.alphaLongitudinalAvailable = False
  cp.alternativeExperience = 0
  cfg = structs.CarParams.SafetyConfig()
  cfg.safetyModel = structs.CarParams.SafetyModel.silent
  cp.safetyConfigs = [cfg]
  return cp


class Car:
  CI: CarInterfaceBase
  RI: RadarInterfaceBase
  CP: car.CarParams

  def __init__(self) -> None:
    self.can_sock = messaging.sub_sock('can', timeout=20)
    self.frame = 0
    self.pm = messaging.PubMaster(['carState', 'carParams', 'carOutput', 'radarTracks'])

    self.can_rcv_cum_timeout_counter = 0

    self.params = Params()

    self.CP = recorder_params()
    self.CI = RecorderInterface(self.CP)
    self.RI = RecorderInterface.RadarInterface(self.CP)
    # Do not pollute the active branch's cached fingerprint.
    raw = self.CP.to_bytes()
    self.params.put("CarParams", raw, block=True)

    self.params.put("CarParamsPersistent", raw, block=True)

    # card is driven by can recv, expected at 100Hz
    self.rk = Ratekeeper(100, print_delay_threshold=None)

  def state_update(self) -> tuple[car.CarState, structs.RadarDataT | None]:
    """carState update loop, driven by can"""

    can_strs = messaging.drain_sock_raw(self.can_sock, wait_for_one=True)
    can_list = can_capnp_to_list(can_strs)

    # Update carState from CAN
    CS = self.CI.update(can_list)

    # Update radar tracks from CAN
    RD: structs.RadarDataT | None = self.RI.update(can_list)


    can_rcv_valid = len(can_strs) > 0

    # Check for CAN timeout
    if not can_rcv_valid:
      self.can_rcv_cum_timeout_counter += 1

    # Report only OEM cruise data, independent of hypothetical C4 commands.
    CS.vCruise = float(CS.cruiseState.speed * 3.6)
    CS.vCruiseCluster = float(CS.cruiseState.speedCluster * 3.6)
    return CS, RD

  def state_publish(self, CS: car.CarState, RD: structs.RadarDataT | None):
    """carState and carParams publish loop"""

    # carParams - logged every 50 seconds (> 1 per segment)
    if self.frame % int(50. / DT_CTRL) == 0:
      cp_send = messaging.new_message('carParams')
      cp_send.valid = True
      cp_send.carParams = self.CP
      self.pm.send('carParams', cp_send)

    # Publish a neutral output so consumers never see a stale actuator value.
    co_send = messaging.new_message('carOutput')
    co_send.valid = True
    co_send.carOutput.actuatorsOutput = structs.CarControl.Actuators()
    self.pm.send('carOutput', co_send)

    cs_send = messaging.new_message('carState')
    cs_send.valid = CS.canValid
    cs_send.carState = CS
    cs_send.carState.canErrorCounter = self.can_rcv_cum_timeout_counter
    cs_send.carState.cumLagMs = -self.rk.remaining * 1000.
    self.pm.send('carState', cs_send)

    if RD is not None:
      tracks_msg = messaging.new_message('radarTracks')
      # only CAN errors are invalid like carState, selfdrived handles the radar's own errors
      tracks_msg.valid = not RD.errors.canError
      tracks_msg.radarTracks = RD
      self.pm.send('radarTracks', tracks_msg)

  def step(self):
    CS, RD = self.state_update()
    self.state_publish(CS, RD)
    self.frame += 1

  def card_thread(self):
    while True:
      self.step()
      self.rk.monitor_time()


def main():
  config_realtime_process(4, Priority.CTRL_HIGH)
  car = Car()
  car.card_thread()


if __name__ == "__main__":
  main()
