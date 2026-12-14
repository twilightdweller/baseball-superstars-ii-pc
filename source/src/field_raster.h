#ifndef BS2_FIELD_RASTER_H
#define BS2_FIELD_RASTER_H
#include "live_field.h"

typedef struct {
    const uint8_t *index, *blend;
    const uint32_t *pixels;
    uint32_t width, count;
} BS2FieldArt;

int bs2_field_art_open(BS2FieldArt *art,const void *data,size_t size);
void bs2_field_paint(const BS2FieldArt *art,const BS2FieldSprite *ops,unsigned count,
                     const BS2TrailLine *lines,unsigned line_count,uint32_t *screen);
#endif
