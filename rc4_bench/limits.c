/* Unit checks on the pinned upstream simulator only. */
#include <assert.h>
#include "opendbc/safety/tests/libsafety/safety.c"
#ifdef NDEBUG
#error Assertions are required
#endif

int main(void) {
  for (int hybrid = 0; hybrid <= 1; ++hybrid) {
    for (int enabled = 0; enabled <= 1; ++enabled) {
      for (int demand = 0; demand <= 256; ++demand) {
        assert(set_safety_hooks(SAFETY_HONDA_NIDEC, hybrid ? 292 : 260) == 0);
        init_tests();
        set_controls_allowed(enabled);
        CANPacket_t m = {.addr = 0x1fa, .data_len_code = 8};
        int offset = hybrid ? 6 : 0;
        m.data[offset] = demand >> 2;
        m.data[offset+1] = (demand & 3) << 6;
        assert(safety_tx_hook(&m) == (demand == 0 || (enabled && demand <= 255)));
      }
      for (int torque = -256; torque <= 256; ++torque) {
        assert(set_safety_hooks(SAFETY_HONDA_NIDEC, hybrid ? 292 : 260) == 0);
        init_tests();
        set_controls_allowed(enabled);
        CANPacket_t m = {.addr = 0x194, .data_len_code = 4};
        m.data[0] = (uint16_t)torque >> 8;
        m.data[1] = (uint16_t)torque & 255;
        assert(safety_tx_hook(&m) == (enabled || torque == 0));
      }
    }
  }
  puts("PASS: 1028 brake limit and 2052 steering gating cases (isolated initial states)");
}
