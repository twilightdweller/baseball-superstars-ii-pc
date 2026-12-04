#ifndef BS2_HOME_RUN_H
#define BS2_HOME_RUN_H

#include "walk.h"

typedef struct {
    uint8_t group, batter, call_tick, duration;
    uint16_t end_tick, occupied;
    uint32_t map_offset;
    BS2WalkRoute routes[7];
} BS2HomeRun;

typedef struct {
    unsigned tick, bases, score_tick;
    BS2Point3 position;
    unsigned lead_slot, lead_base, lead_scored;
    BS2Point3 lead_position;
} BS2HomeRunState;

int bs2_find_home_run(const uint8_t *data, size_t size, int group, unsigned order,
                      int batter, int occupied, BS2HomeRun *play);
int bs2_step_home_run(BS2AtBat *ab, BS2HomeRunState *state, const BS2HomeRun *play, unsigned until);

#endif
