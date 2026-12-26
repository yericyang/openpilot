/* Offline only. No interface to a CAN device. */
#include <assert.h>
#include "opendbc/safety/tests/libsafety/safety.c"
#ifdef NDEBUG
#error Assertions are required
#endif
static void select_mode(int flags) {
  assert(set_safety_hooks(SAFETY_HONDA_NIDEC, flags) == 0);
  init_tests();
}
int main(void) {
  select_mode(260);
  set_honda_fwd_brake(false);
  assert(safety_fwd_hook(2, 0x1FA) == -1);
  set_honda_fwd_brake(true);
  assert(safety_fwd_hook(2, 0x1FA) == 0);
  select_mode(772);
  for (int enabled = 0; enabled < 2; ++enabled) {
    set_controls_allowed(enabled);
    for (int aeb = 0; aeb < 2; ++aeb) {
      set_honda_fwd_brake(aeb);
      assert(safety_fwd_hook(2, 0x1FA) == 0);
      assert(safety_fwd_hook(2, 0x30C) == 0);
      assert(safety_fwd_hook(2, 0x194) == -1);
      assert(safety_fwd_hook(2, 0xE4) == -1);
      assert(safety_fwd_hook(2, 0x33D) == -1);
    }
    for (int bus = 0; bus < 3; bus++) {
      for (int addr = 0; addr < 2048; addr++) {
        for (int dlc = 0; dlc <= 8; dlc++) {
          CANPacket_t m = {.addr = addr, .bus = bus, .data_len_code = dlc};
          bool permitted = bus == 0 && ((addr == 0x194 && dlc == 4) || (addr == 0x33D && dlc == 5));
          assert(safety_tx_hook(&m) == permitted);
        }
      }
    }
    CANPacket_t steer = {.addr=0x194, .data_len_code=4, .data={1}};
    assert(safety_tx_hook(&steer) == (enabled != 0));
  }
  // Exercise the Honda PCM disengagement path in the simulated safety hook.
  CANPacket_t cruise = {.addr=0x17C, .data_len_code=8};
  set_controls_allowed(true);
  cruise.data[7] = honda_compute_checksum(&cruise);
  assert(safety_rx_hook(&cruise));
  assert(!get_controls_allowed());
  set_relay_malfunction(true);
  assert(safety_fwd_hook(2, 0x1FA) == -1);
  CANPacket_t hud = {.addr=0x33D, .data_len_code=5};
  assert(!safety_tx_hook(&hud));
  select_mode(260);
  set_honda_fwd_brake(false);
  assert(safety_fwd_hook(2, 0x1FA) == -1);
  puts("PASS: OEM brake routing, steering boundaries, relay fault, 110592 host TX combinations");
  return 0;
}
