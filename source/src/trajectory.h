#ifndef BS2_TRAJECTORY_H
#define BS2_TRAJECTORY_H

#include "batted_flight.h"

enum { BS2_TRAJECTORY_LIMIT = 150 };

/* The caller owns the path for the lifetime of the returned flight.
   Order advances only after a complete trajectory has been generated. */
int bs2_generate_flight(const uint8_t *data, size_t size, int pattern, unsigned *order,
                        BS2Point3 path[BS2_TRAJECTORY_LIMIT], BS2Flight *flight);
#endif
