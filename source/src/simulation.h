#ifndef BS2_SIMULATION_H
#define BS2_SIMULATION_H
#include "live_field.h"

typedef struct {
    uint32_t seed;
    uint8_t slot, changed;
    uint8_t play[0x180];
} BS2CpuPitch;

/* Use an independent copy of the original initialized memory image. */
int bs2_cpu_begin(BS2LiveField *cpu,unsigned slot,const uint8_t *play,uint32_t seed);
/* 0 = another pitch, 1 = third out, negative = rejected state or translation fault. */
int bs2_cpu_pitch(BS2LiveField *cpu,BS2CpuPitch *result);
#endif
