#ifndef BS2_WALK_H
#define BS2_WALK_H

#include "ground_out.h"

typedef struct {
    BS2Point3 start, bag;
    int32_t speed;
} BS2WalkRoute;

typedef struct {
    uint8_t count, players, end_tick, reserved;
    uint32_t map_offset;
    BS2WalkRoute routes[4]; /* Batter first, then forced runners in base order. */
} BS2WalkPlay;

typedef struct {
    unsigned tick;
    uint8_t slots[4];
    unsigned arrived, scored;
    BS2Point3 positions[4];
} BS2Walk;

int bs2_find_walk(const uint8_t *data, size_t size, unsigned count, unsigned players, BS2WalkPlay *play);
int bs2_step_walk(BS2AtBat *ab, BS2Walk *walk, const BS2WalkPlay *play, unsigned until);

#endif
