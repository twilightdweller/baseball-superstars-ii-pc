#ifndef BS2_LIVE_FIELD_H
#define BS2_LIVE_FIELD_H
#include "fly_out.h"
#include "batted_flight.h"
typedef struct { int32_t x,y,depth; uint16_t sheet,frame,op; uint16_t parameter; } BS2FieldSprite;
typedef struct {
    int32_t x,y,end_x,end_y;
    uint16_t color,alpha;
} BS2TrailLine;
typedef struct BS2LiveField BS2LiveField;
BS2LiveField *bs2_field_open(const void *image,size_t size);
BS2LiveField *bs2_field_copy(const BS2LiveField *src);
void bs2_field_close(BS2LiveField *f);
int bs2_field_begin(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned order);
int bs2_field_prepare_pitch(BS2LiveField *f,BS2AtBat *ab);
int bs2_field_begin_game(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned *order,
                         uint32_t seed,BS2Flight *flight);
enum BS2RunnerControl {
    BS2_RUN_RETURN=-1, BS2_RUN_AUTO=0, BS2_RUN_ADVANCE=1,
    BS2_RUN_FIRST, BS2_RUN_SECOND, BS2_RUN_THIRD, BS2_RUN_HOME
};
int bs2_field_runner_control(BS2LiveField *f,int control);
int bs2_field_runner_mode(const BS2LiveField *f);
int bs2_field_runner_positions(BS2LiveField *f,uint32_t bases[4]);
uint32_t bs2_field_seed(BS2LiveField *f);
int bs2_field_tick(BS2LiveField *f,BS2AtBat *ab);
int bs2_field_frame(BS2LiveField *f,const BS2MapDraw **commands);
int bs2_field_sprites(const BS2LiveField *f,const BS2FieldSprite **commands);
int bs2_field_lines(const BS2LiveField *f,const BS2TrailLine **lines);
uint32_t bs2_field_fault(BS2LiveField *f,uint32_t *address);
#endif
