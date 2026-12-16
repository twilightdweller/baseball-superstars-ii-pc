/* Test DLL only. Expose the guest state for independent ARM comparisons. */
#include "src/program.h"

int bs2_test_arithmetic(BS2Program *p,uint32_t pc,uint32_t *words){
    BS2LiveField *ctx=program_context(p);
    Machine *m=runtime_machine(ctx);
    m->r[3]=words[3];
    runtime_enter(ctx,pc,FIELD_RETURN,words[0],words[1],words[2]);
    memcpy(words,m->r,2*sizeof *words);
    return m->failed?-1:0;
}

const uint8_t *bs2_test_snapshot(BS2Program *p,uint32_t *regs,uint8_t *visited){
    Machine *m=runtime_machine(program_context(p));
    memcpy(regs,m->r,15*sizeof(uint32_t));
    regs[15]=m->pc;
    regs[16]=m->failed;regs[17]=m->address;regs[18]=m->heap;
    regs[19]=program_reads(p);regs[20]=program_speed(p);regs[21]=program_ui(p);
    regs[22]=program_save_reads(p);regs[23]=program_save_writes(p);
    memcpy(visited,program_visited(p),PROGRAM_COVERAGE_SIZE);
    return m->memory;
}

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
