#ifndef BS2_RUNTIME_H
#define BS2_RUNTIME_H

/* Shared entry ABI for routines compiled from the supported APK. A caller
   can run a complete function or stop at the next enclosing-loop boundary. */
#include "field_machine.h"
#include "live_field.h"

enum { PLAY=0x490000, ATT_ENTRY=0x512000, DEF_ENTRY=0x512400, RM=0x580000,
       RUNNERS=0x570000, SEED=0x2fd35c, SIM=0x640000 };
typedef struct {
    const char *path;
    const uint8_t *data;
    uint32_t size;
} RuntimeResource;
typedef struct {
    const RuntimeResource *files;
    unsigned count, locale, loads;
    struct BS2Program *program;
} RuntimePlatform;
BS2LiveField *runtime_open(const void *image,size_t size,RuntimePlatform *platform);
int runtime_service(Machine *m,RuntimePlatform *platform);
int program_service(Machine *m,RuntimePlatform *platform);
uint32_t runtime_resume(BS2LiveField *context,uint32_t stop);
int runtime_start(BS2LiveField *context,uint32_t width,uint32_t height);
uint32_t runtime_alloc(Machine *m,uint32_t bytes);
Machine *runtime_machine(BS2LiveField *context);
uint32_t runtime_enter(BS2LiveField *context, uint32_t pc, uint32_t stop,
                       uint32_t a, uint32_t b, uint32_t c);
static inline uint32_t call(BS2LiveField *context, uint32_t pc,
                            uint32_t a, uint32_t b, uint32_t c) {
    return runtime_enter(context,pc,FIELD_RETURN,a,b,c);
}
#endif
