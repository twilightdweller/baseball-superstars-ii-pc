#ifndef BS2_LIVE_FIELD_H
#define BS2_LIVE_FIELD_H
#include "fly_out.h"
typedef struct { int32_t x,y,depth; uint16_t sheet,frame,op; uint16_t parameter; } BS2FieldSprite;
typedef struct BS2LiveField BS2LiveField;
BS2LiveField *bs2_field_open(const void *image,size_t size);
void bs2_field_close(BS2LiveField *f);
int bs2_field_begin(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned order);
int bs2_field_tick(BS2LiveField *f,BS2AtBat *ab);
int bs2_field_frame(BS2LiveField *f,const BS2MapDraw **commands);
int bs2_field_sprites(const BS2LiveField *f,const BS2FieldSprite **commands);
uint32_t bs2_field_fault(BS2LiveField *f,uint32_t *address);
#endif
