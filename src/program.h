#ifndef BS2_PROGRAM_H
#define BS2_PROGRAM_H
#include "runtime.h"

/* A profile is a private virtual filesystem. No guest path is passed to
   Windows. A caller can retain a successful snapshot for the next session. */
enum { BS2_SAVE_FILES=32, BS2_SAVE_CAPACITY=32768, BS2_PATH_SIZE=64 };
typedef struct {
    char name[BS2_PATH_SIZE];
    uint32_t size;
    uint8_t bytes[BS2_SAVE_CAPACITY];
} BS2Save;
typedef struct { BS2Save files[BS2_SAVE_FILES]; } BS2Profile;
typedef struct BS2Program BS2Program;
/* The callback runs on the caller's thread. BS2_SOUND_STOP ends both channels. */
enum { BS2_SOUND_STOP=-1 };
typedef void (*BS2Sound)(void *user,int id,unsigned volume,unsigned loop);

/* The image and raw APK asset buffers must remain valid for this session. */
BS2Program *bs2_program_open(const void *image,size_t size,const RuntimeResource *files,
                             unsigned count,unsigned locale,uint64_t milliseconds,
                             const BS2Profile *initial);
void bs2_program_close(BS2Program *program);
void bs2_program_set_sound(BS2Program *program,BS2Sound sound,void *user);
int bs2_program_start(BS2Program *program,unsigned width,unsigned height);
/* Copy the RGB565 upload with any active Windows points panel. */
int bs2_program_render(BS2Program *program,uint64_t milliseconds,uint16_t *pixels,size_t count);
enum { BS2_TOUCH_DOWN=23, BS2_TOUCH_UP=24, BS2_TOUCH_MOVE=25 };
int bs2_program_touch(BS2Program *program,unsigned event,unsigned x,unsigned y);
/* Zero on success, positive while a write is open, negative on failure. */
int bs2_program_save(const BS2Program *program,BS2Profile *out);
uint64_t program_revision(const BS2Program *program);
int program_offline_request(const BS2Program *program);
BS2Runtime *program_context(BS2Program *program);
unsigned program_reads(const BS2Program *program);
unsigned program_save_reads(const BS2Program *program);
unsigned program_save_writes(const BS2Program *program);
unsigned program_speed(const BS2Program *program);
unsigned program_ui(const BS2Program *program);
const uint8_t *program_visited(const BS2Program *program);
enum { PROGRAM_COVERAGE_SIZE=0x1c0000/16 };
#endif
