#ifndef BS2_WALK_H
#define BS2_WALK_H

#include "ground_out.h"

typedef struct {
    BS2Point3 start, bag;
    int32_t speed;
} BS2WalkRoute;

typedef struct {
    uint8_t batter, lead, end_tick, reserved;
    uint32_t map_offset;
    BS2WalkRoute routes[2]; /* Batter to first, then forced runner to second. */
} BS2WalkPlay;

typedef struct {
    unsigned tick;
    uint8_t lead_slot;
    BS2Point3 positions[2];
} BS2Walk;

int bs2_find_walk(const uint8_t *data, size_t size, int batter, int lead, BS2WalkPlay *play);
int bs2_step_walk(BS2AtBat *ab, BS2Walk *walk, const BS2WalkPlay *play, unsigned until);

#endif
