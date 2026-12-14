/* Test DLL only. Expose the state at the first virtual EvAppStart call. */
#include "src/runtime.h"

int bs2_test_startup(const void *image,size_t size,unsigned width,unsigned height,
                     uint32_t *regs,uint8_t *memory,size_t capacity){
    if(!regs || !memory || capacity!=FIELD_MEMORY)return -1;
    RuntimePlatform platform={0};
    BS2LiveField *ctx=runtime_open(image,size,&platform);
    if(!ctx)return -1;
    int result=runtime_start(ctx,width,height);
    Machine *m=runtime_machine(ctx);
    memcpy(regs,m->r,15*sizeof(uint32_t));
    regs[15]=m->pc;
    memcpy(memory,m->memory,capacity);
    if(m->failed)result=-(int)m->failed;
    bs2_field_close(ctx);
    return result;
}
