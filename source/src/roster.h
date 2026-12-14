#ifndef BS2_ROSTER_H
#define BS2_ROSTER_H
#include "runtime.h"

enum { BS2_TEAM_SIZE=0x4e4, BS2_TEAMS=20, BS2_ROSTER_SIZE=BS2_TEAMS*BS2_TEAM_SIZE+5*52+5*44 };
/* Load the standard teams and both ace pools into one caller-owned buffer.
   Resource names and decompressed GXL data belong to the caller. */
int bs2_load_rosters(const void *image,size_t size,unsigned language,
                     const RuntimeResource *files,unsigned count,void *output,size_t capacity);
#endif
