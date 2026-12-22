/* Test DLL only. Expose the guest state for independent ARM comparisons. */
#include "program.h"

/* Exercise a real back edge in inflate_fast with a small private buffer.
   Enter at the byte copy, then leave before the routine's next block. */
int bs2_test_loop(void){
    enum { COPY=0x1b671c, STACK=0x1000, SOURCE=0x1400, DEST=0x1800 };
    for(unsigned trial=0;trial<3;trial++){
        uint8_t memory[0x2000]={0};
        uint8_t coverage[PROGRAM_COVERAGE_SIZE]={0};
        Machine machine={0},*m=&machine;
        m->memory=memory;m->capacity=sizeof memory;
        m->coverage=coverage;
        m->pc=COPY;m->r[13]=STACK;
        m->r[1]=4;m->r[2]=DEST;
        SW(STACK+24,trial==2?0:SOURCE);
        memcpy(memory+SOURCE+2,"abcd",4);
        /* Stop address, exhausted budget and invalid memory, respectively. */
        m->stop=trial==0?COPY:GUEST_RETURN;
        m->remaining=1;
        runtime_dispatch(m);
        unsigned taken=trial==1;
        if(m->pc!=COPY || m->remaining!=1-taken || m->r[3]!=1+taken)return 1;
        if(coverage[COPY>>4]!=(taken<<((COPY>>1)&7)))return 2;
        if(trial==2){
            if(m->failed!=COPY || m->address!=2)return 3;
        }else if(m->failed || memcmp(memory+DEST+2,"ab",1+taken))return 4;
    }
    return 0;
}

int bs2_test_arithmetic(BS2Program *p,uint32_t pc,uint32_t *words){
    BS2Runtime *ctx=program_context(p);
    Machine *m=runtime_machine(ctx);
    m->r[3]=words[3];
    runtime_enter(ctx,pc,GUEST_RETURN,words[0],words[1],words[2]);
    memcpy(words,m->r,2*sizeof *words);
    return m->failed?-1:0;
}

/* Used by the input driver only. Consume one frame's entry hits without
   modifying the game's memory or the separate ARM comparison run. */
void bs2_test_take_coverage(BS2Program *p,uint8_t *visited){
    Machine *m=runtime_machine(program_context(p));
    memcpy(visited,m->coverage,PROGRAM_COVERAGE_SIZE);
    memset(m->coverage,0,PROGRAM_COVERAGE_SIZE);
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
    if(!regs || !memory || capacity!=INITIAL_MEMORY)return -1;
    RuntimePlatform platform={0};
    BS2Runtime *ctx=runtime_open(image,size,&platform);
    if(!ctx)return -1;
    int result=runtime_start(ctx,width,height);
    Machine *m=runtime_machine(ctx);
    memcpy(regs,m->r,15*sizeof(uint32_t));
    regs[15]=m->pc;
    memcpy(memory,m->memory,capacity);
    if(m->failed)result=-(int)m->failed;
    runtime_close(ctx);
    return result;
}
