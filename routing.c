/* Host-only routing decisions on a passive log. No live interfaces or firmware. */
#include <stdio.h>
#include <string.h>
#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif
#define main isolated_tests
#include "offline.c"
#undef main

int main(void) {
#ifdef _WIN32
  _setmode(_fileno(stdin), _O_BINARY);
#endif
  unsigned char row[11];
  unsigned brake=0, legacy=0, steer=0, hud=0, denied=0;
  select_mode(772);
  set_controls_allowed(true);
  while (fread(row,1,sizeof(row),stdin)==sizeof(row)) {
    int addr=row[0] + (row[1]<<8);
    int dest=safety_fwd_hook(2,addr);
    if (addr==0x1FA) {
      brake += dest==0;
      CANPacket_t tx={.addr=addr,.bus=0,.data_len_code=row[2]};
      memcpy(tx.data,row+3,8);
      denied += !safety_tx_hook(&tx);
      select_mode(260);
      set_honda_fwd_brake(false);
      legacy += safety_fwd_hook(2,addr)==0;
      select_mode(772);
      set_controls_allowed(true);
    } else if (addr==0x194 || addr==0xE4) steer += dest==-1;
    else if (addr==0x33D) hud += dest==-1;
    else if (addr==0x30C) assert(dest==0);
  }
  assert(!ferror(stdin));
  printf("{\"candidate_brake_pass\":%u,\"base_brake_pass\":%u,\"factory_steer_block\":%u,\"factory_hud_block\":%u,\"brake_host_rejections\":%u}\n",brake,legacy,steer,hud,denied);
  return 0;
}
