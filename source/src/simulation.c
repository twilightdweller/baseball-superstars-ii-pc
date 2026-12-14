#include "runtime.h"
#include "simulation.h"

int bs2_cpu_begin(BS2LiveField *cpu,unsigned slot,const uint8_t *play,uint32_t seed){
    if(!cpu || !play || slot>=9 || play[6] || play[9]!=1 || play[10] ||
       !play[0x12f] || play[0x12f]>127 || play[0x12d]!=9)return -1;
    Machine *m=runtime_machine(cpu);
    if(m->failed || W(SIM+0x60)!=PLAY || W(SIM+0x74)!=ATT_ENTRY ||
       W(SIM+0x78)!=DEF_ENTRY || W(SIM+0x80)!=RM || W(0xecb74)!=0x12f)return -1;
    call(cpu,0xc84d4,RM,0,0); /* RemoveAll */
    memset(m->memory+PLAY,0,0x180);
    SB(PLAY+9,1);
    /* The inning, line score and totals belong to this game. Keep the
       batter's previous call and fielding flags out of the new half. */
    memcpy(m->memory+PLAY+0x12d,play+0x12d,0x144-0x12d);
    memcpy(m->memory+PLAY+0x158,play+0x158,2);
    SB(ATT_ENTRY+0x32,slot);
    SB(ATT_ENTRY+0x295,0);
    SW(SEED,seed);
    return m->failed?-1:0;
}

int bs2_cpu_pitch(BS2LiveField *cpu,BS2CpuPitch *result){
    if(!cpu || !result)return -1;
    Machine *m=runtime_machine(cpu);
    unsigned slot=B(ATT_ENTRY+0x32),outs=B(PLAY+6),score=B(PLAY+0x143);
    if(m->failed || slot>=9 || outs>=3 || B(PLAY+9)!=1 || !B(PLAY+0x12f))return -1;
    call(cpu,0xd7f64,PLAY,0,0); /* ResetSession */
    SW(SIM+0xc4,0);
    /* Enter the pitch selector inside CSimulation::Simulate. The prologue
       keeps this in r4 and loads r6 from the inning-offset literal. Stop
       on the branch back to the batter check, before starting a new pitch. */
    m->r[4]=SIM;
    m->r[6]=W(0xecb74);
    runtime_enter(cpu,0xecb1e,0xecaf8,0,0,0);
    if(m->failed || m->r[13]!=FIELD_STACK)return -1;
    unsigned changed=B(ATT_ENTRY+0x295);
    if(changed){
        unsigned expected=B(ATT_ENTRY+0x297);
        if(expected!=(slot+1)%9)return -1;
        call(cpu,0xcc67c,ATT_ENTRY,1,0); /* UpdatePlayer */
        if(B(ATT_ENTRY+0x32)!=expected || B(ATT_ENTRY+0x295))return -1;
        call(cpu,0xd7ed4,PLAY,0,0); /* ResetSB */
    }
    if(m->failed || B(PLAY+6)<outs || B(PLAY+6)>3 ||
       B(PLAY+0x143)<score || B(PLAY+0x143)>score+4)return -1;
    result->seed=W(SEED);
    result->slot=(uint8_t)B(ATT_ENTRY+0x32);
    result->changed=(uint8_t)changed;
    memcpy(result->play,m->memory+PLAY,sizeof result->play);
    return result->play[6]==3;
}
