#include "runtime.h"
#include <limits.h>

/* Locals and relocated globals in the single supported Android build. */
enum { DEFENSE=0x4a0000, GAME=0x440000, ENV=0x1f9d44,
       DEFENSE_STATIC=0x1f9d4c, PITCH=0x610000, MAP=0x5c0000 };
struct BS2LiveField {
    Machine machine;
    RuntimePlatform *platform;
    unsigned tick, inning, finished, sprite_count;
    BS2FieldSprite sprites[512];
    BS2TrailLine lines[20];
    unsigned line_count,alpha;
    uint8_t id[4];
    int runner_key,runner_mode;
};
static uint32_t little(const uint8_t *p){uint32_t v;memcpy(&v,p,4);return v;}
static int object_index(uint32_t p){
    if(p<0x590000 || p>0x590600 || ((p-0x590000)%512))return -1;
    return (int)((p-0x590000)/512);
}

BS2LiveField *runtime_open(const void *image,size_t size,RuntimePlatform *platform){
    const uint8_t *data=image;
    if(!data || size<20 || memcmp(data,platform?"RTM1":"FLD1",4))return NULL;
    uint32_t pages=little(data+8),variants=little(data+12);
    if(variants>size-20 || pages>(size-20-variants)/260 ||
       20+(size_t)variants+(size_t)pages*260!=size)return NULL;
    BS2LiveField *f=calloc(1,sizeof(*f));
    if(!f)return NULL;
    f->platform=platform;
    Machine *m=&f->machine;
    m->capacity=platform && platform->program?PROGRAM_MEMORY:FIELD_MEMORY;
    m->memory=calloc(1,m->capacity);
    if(!m->memory){free(f);return NULL;}
    m->image=data;m->image_size=size;m->heap=little(data+4);m->ball=little(data+16);
    size_t pos=20;
    for(unsigned i=0;!platform && i<24;i++){
        if(pos+4>20+(size_t)variants)goto invalid;
        unsigned n=little(data+pos);pos+=4;
        if(n>(20+variants-pos)/8)goto invalid;
        m->counts[i]=n;m->variants[i]=data+pos;pos+=8*n;
    }
    if(pos!=20+(size_t)variants)goto invalid;
    for(;pos<size;pos+=260){
        uint32_t a=little(data+pos);
        if(!valid(m,a,256))goto invalid;
        memcpy(m->memory+a,data+pos+4,256);
    }
    if(m->heap<0x1000 || m->heap>=0xc00000)goto invalid;
    return f;
invalid:
    bs2_field_close(f);return NULL;
}
BS2LiveField *bs2_field_open(const void *image,size_t size){
    return runtime_open(image,size,NULL);
}
void bs2_field_close(BS2LiveField *f){if(f){free(f->machine.memory);free(f);}}
/* The only mutable allocation outside the struct is the translated address
   space. Variant and image pointers refer to immutable executable resources. */
BS2LiveField *bs2_field_copy(const BS2LiveField *src){
    if(!src || src->platform)return NULL;
    BS2LiveField *copy=malloc(sizeof *copy);
    if(!copy)return NULL;
    *copy=*src;
    copy->machine.memory=malloc(FIELD_MEMORY);
    if(!copy->machine.memory){free(copy);return NULL;}
    memcpy(copy->machine.memory,src->machine.memory,FIELD_MEMORY);
    return copy;
}
uint32_t bs2_field_fault(BS2LiveField *f,uint32_t *address){
    if(!f)return 1;if(address)*address=f->machine.address;return f->machine.failed;
}
static uint32_t quotient(uint32_t a,uint32_t b){
    if(!b)return 0;
    return (uint32_t)((int64_t)(int32_t)a/(int32_t)b);
}
enum { SPRITES=0x690000, TILE_BASE=0x6a1000, TILE_DRAW=0x6b0000,
       ALERT_DRAW=0x6b0100, ANIMATIONS=0x6c0000, ALERT_FRAMES=0x6c9000 };
static void append_sprite(BS2LiveField *f,uint32_t x,uint32_t y,uint32_t depth,
                          unsigned sheet,unsigned frame,unsigned op,unsigned parameter){
    if(f->sprite_count>=512 || sheet>UINT16_MAX || frame>UINT16_MAX || op>UINT16_MAX){
        fault(&f->machine,f->machine.pc);return;
    }
    f->sprites[f->sprite_count++]=(BS2FieldSprite){(int32_t)x,(int32_t)y,(int32_t)depth,
        (uint16_t)sheet,(uint16_t)frame,(uint16_t)op,(uint16_t)parameter};
}
uint32_t runtime_alloc(Machine *m,uint32_t bytes){
    uint32_t size=bytes?(bytes+7)&~7u:8;
    /* Keep the stack and return sentinel outside the heap. A full program
       has a second allocation region for the touch interface and scenes. */
    if(m->capacity>FIELD_MEMORY && m->heap<FIELD_MEMORY &&
       (m->heap>=0xc00000 || size>=0xc00000-m->heap))m->heap=FIELD_MEMORY;
    uint32_t end=m->heap>=FIELD_MEMORY?m->capacity:0xc00000;
    if(size<bytes || m->heap>end || size>end-m->heap){
        fault(m,m->pc);return 0;
    }
    uint32_t ptr=m->heap;
    m->heap+=size;
    return ptr;
}
/* Soft-float EABI arguments are passed as little-endian register pairs. */
static float as_float(uint32_t bits){
    float v;memcpy(&v,&bits,sizeof v);return v;
}
static uint32_t float_bits(float v){
    uint32_t bits;memcpy(&bits,&v,sizeof bits);return bits;
}
static double as_double(const uint32_t *words){
    double v;memcpy(&v,words,sizeof v);return v;
}
static uint32_t truncate_integer(double v){
    if(v!=v)return 0;
    if(v>=2147483648.0)return INT32_MAX;
    if(v<=-2147483648.0)return (uint32_t)INT32_MIN;
    return (uint32_t)(int32_t)v;
}
static int service(BS2LiveField *f){
    Machine *m=&f->machine;
    uint32_t *r=m->r,a=r[0],b=r[1],n=r[2],pc=m->pc;
    if(f->platform){
        if(runtime_service(m,f->platform)){
            m->pc=r[14]&~1u;return 1;
        }
        /* A full boot owns its objects and its allocator. Exclude every
           field fixture override, including the skipped statistics calls. */
        if(f->platform->program && pc<0x1baef8 && pc!=0x7764c &&
           pc!=0x77784 && pc!=0x77850)return 0;
    }
    if(bs2_field_skipped(pc)){
        if(pc==0xc60b0 || pc==0xc6394 || pc==0xc38f0)r[0]=0;
    }else switch(pc){
    case 0x17daa0:r[0]=SPRITES+b*256;break;
    case 0x17dc04:r[0]=SPRITES+b*256+128;break;
    case 0x192500:break;
    case 0x18893c: /* MC_grpSetContext */
        if(b==4)f->alpha=n&255;
        break;
    case 0x7cde0:f->alpha=255;break;
    case 0x7ed78: /* CGsGraphics::DrawLine */
        if(f->line_count>=20){fault(m,pc);break;}
        f->lines[f->line_count++]=(BS2TrailLine){(int32_t)b,(int32_t)n,(int32_t)r[3],
            (int32_t)W(r[13]),(uint16_t)W(r[13]+4),(uint16_t)f->alpha};
        break;
    case ALERT_DRAW: /* Draw calls this after flushing the sorted sprites. */
        append_sprite(f,b,n,INT32_MAX,6,(a-ALERT_FRAMES)/32,r[3],W(r[13]));break;
    case TILE_DRAW:
        append_sprite(f,b,n,0x80000000u,11,(a-TILE_BASE)/32,r[3],W(r[13]));break;
    case 0xd3938: /* Direct PZX overlay in DrawDefenseGround. */
        append_sprite(f,r[3],W(r[13]),0x80000000u,(a-SPRITES)/256,b,W(r[13]+4),W(r[13]+8));break;
    case 0xcfcdc:case 0xcfd10:{
        unsigned sheet=(W(r[13])-SPRITES)/256,frame=W(r[13]+4);
        if(sheet==101 && r[14]==0xaefb9 && r[4]<4){
            uint32_t runner=W(RUNNERS+4*r[4]);
            if(W(runner+0x9c)==0)sheet=102;
        }
        if(pc==0xcfcdc && !sheet){
            if(frame>=W(ANIMATIONS+12)){fault(m,pc);break;}
            uint32_t obj=W(ANIMATIONS+256+4*frame);
            frame=W(W(obj+16)+12*B(W(obj+8)));
        }
        append_sprite(f,b,n,r[3],sheet,frame,W(r[13]+8),W(r[13]+12));break;
    }
    case 0xc897c:{
        int dst=object_index(a),src=object_index(b);
        if(dst>=0 && src>=0)f->id[dst]=f->id[src];
        return 0; /* Run the original assignment as well. */
    }
    case 0x17ee70:
        if(f->platform)return 0; /* Run the translated data manager's GetOption. */
        r[0]=0x5b2000;break;
    case 0xd8ea0:
        if(a!=ATT_ENTRY && a!=DEF_ENTRY){fault(m,pc);break;}
        r[0]=a==ATT_ENTRY?0x514000:0x513000;break;
    case 0x77784:case 0x7764c:
        if(valid(m,a,n) && valid(m,b,n))memmove(m->memory+a,m->memory+b,n);
        break;
    case 0x77850:if(valid(m,a,n))memset(m->memory+a,b&255,n);break;
    case 0x189af8:case 0x18d294:break;
    case 0x189b18:case 0x18d2a4:case 0x18d2ac:r[0]=runtime_alloc(m,a);break;
    case 0x1baef8:r[0]=b?a/b:0;break;
    case 0x1bafa4:r[0]=b?a/b:0;r[1]=b?a%b:a;break;
    case 0x1bafbc:r[0]=quotient(a,b);break;
    case 0x1bb098:r[0]=quotient(a,b);r[1]=a-r[0]*b;break;
    case 0x1bb0c0:case 0x1bb390:case 0x1bb3b8:{
        double result=pc==0x1bb0c0?as_double(r)+as_double(r+2):
                      pc==0x1bb390?(double)(int32_t)a:(double)as_float(a);
        memcpy(r,&result,sizeof result);break;
    }
    case 0x1bb46c:r[0]=truncate_integer(as_double(r));break;
    case 0x1bb66c:r[0]=float_bits((float)(int32_t)a);break;
    case 0x1bb718:r[0]=float_bits(as_float(a)*as_float(b));break;
    case 0x1bb8b0:r[0]=float_bits(as_float(a)/as_float(b));break;
    case 0x1bbab8:r[0]=as_float(a)<as_float(b);break;
    case 0x1bbaf4:r[0]=as_float(a)>as_float(b);break;
    case 0x1bbb08:r[0]=truncate_integer(as_float(a));break;
    case 0x1bbb78:{
        int64_t x=(int64_t)(((uint64_t)b<<32)|a),y=(int64_t)(((uint64_t)r[3]<<32)|r[2]);
        int64_t q=!y?0:x==INT64_MIN && y==-1?INT64_MIN:x/y;
        uint64_t rem=(uint64_t)x-(uint64_t)q*(uint64_t)y;
        r[0]=(uint32_t)q;r[1]=(uint32_t)((uint64_t)q>>32);r[2]=(uint32_t)rem;r[3]=(uint32_t)(rem>>32);break;
    }
    case 0x1bbb64:{
        uint64_t prod=(((uint64_t)b<<32)|a)*(((uint64_t)r[3]<<32)|r[2]);
        r[0]=(uint32_t)prod;r[1]=(uint32_t)(prod>>32);break;
    }
    case 0xbc5bc:case 0xbc574:case 0xbc434:case 0xbc5a8:{
        if(m->draw_count>=128){fault(m,pc);break;}
        uint8_t shape=(uint8_t)(pc==0xbc5bc?0:pc==0xbc574?1:pc==0xbc434?2:3);
        m->draws[m->draw_count++]=(BS2MapDraw){shape,0,(int16_t)b,(int16_t)n,
            (int16_t)r[3],(int16_t)W(r[13]),(uint16_t)W(r[13]+4)};
        break;
    }
    default:return 0;
    }
    m->pc=r[14]&~1u;return 1;
}
Machine *runtime_machine(BS2LiveField *f){return &f->machine;}
uint32_t runtime_enter(BS2LiveField *f,uint32_t pc,uint32_t stop,uint32_t a,uint32_t b,uint32_t c){
    Machine *m=&f->machine;
    m->pc=pc;m->r[0]=a;m->r[1]=b;m->r[2]=c;m->r[13]=FIELD_STACK;m->r[14]=FIELD_RETURN+1;
    return runtime_resume(f,stop);
}
uint32_t runtime_resume(BS2LiveField *f,uint32_t stop){
    Machine *m=&f->machine;
    unsigned limit=m->pc==0x1876b8?90000000:6000000;
    for(unsigned i=0;!m->failed && m->pc!=stop;++i){
        if(i==limit || m->pc==FIELD_RETURN){fault(m,m->pc);break;}
        if(!service(f))bs2_field_dispatch(m);
    }
    return m->r[0];
}
static int occupants(BS2LiveField *f,uint8_t *slots){
    Machine *m=&f->machine;
    for(unsigned i=0;i<3;++i){
        uint32_t obj=call(f,0xc8528,RM,i+1,1);
        int ix=object_index(obj);
        if(obj && ix<0){fault(m,0xc8528);return -1;}
        slots[i]=obj?f->id[ix]:0;
    }
    return m->failed?-1:0;
}
/* ResetMotion calls ResetSession at 0x16a808 on pitch selection. Preserve
   the count, lineup and runners while dropping the previous contact flags. */
int bs2_field_prepare_pitch(BS2LiveField *f,BS2AtBat *ab){
    if(!f || !ab)return -1;
    Machine *m=&f->machine;
    memcpy(m->memory+PLAY,ab->play,sizeof ab->play);
    call(f,0xd7f64,PLAY,0,0);
    if(m->failed)return -1;
    memcpy(ab->play,m->memory+PLAY,sizeof ab->play);
    return 0;
}
static int begin_play(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned order,
                      uint32_t seed,int game,BS2Flight *flight){
    if(!f || !ab || ab->batting_slot>8 || ab->play[6]>2 || ab->play[9] ||
       (pattern!=-1 && ((unsigned)pattern>=24 || order>=f->machine.counts[pattern])))return -1;
    Machine *m=&f->machine;
    int walk=pattern==-1;
    uint32_t env=W(ENV);
    if(f->inning!=ab->play[0x12f])call(f,0xc84d4,RM,0,0);
    if(game){
        /* Return from simulation (0x178aec), then select pitch (0x17acc2).
           Reload the runner AI before it can publish last inning's runners. */
        if(f->inning!=ab->play[0x12f]){
            call(f,0xac3f0,DEFENSE,0,0);
            call(f,0x982f0,RM,0,0);
            call(f,0x99bac,0,0,0);
            call(f,0x97aa4,1,0,0);
        }
        call(f,0x981b8,RM,1,0);
        call(f,0x982f0,RM,0,0);
        call(f,0x99bac,0,0,0);
        call(f,0x97aa4,1,0,0);
        /* INIT_HANDLER_GSTATE_PITCH and contact event 0x6aa. */
        SW(0x1fbad8,GAME);
        call(f,0x163c0c,15,0,0);
        SW(0x1fbad8,PITCH);
        if(!walk)call(f,0x981b8,RM,1,0);
    }
    f->inning=ab->play[0x12f];
    SB(ATT_ENTRY+0x32,ab->batting_slot);
    SB(ATT_ENTRY+0x295,walk?1:0);SB(ATT_ENTRY+0x297,(ab->batting_slot+1)%9);
    uint8_t slots[]={ab->first_base_slot,ab->second_base_slot,ab->third_base_slot};
    memset(f->id,(int)ab->batting_slot+1,sizeof f->id);
    for(unsigned i=0;i<3;++i){
        uint32_t obj=call(f,0xc8528,RM,i+1,1);
        int ix=object_index(obj);
        if((obj!=0)!=(slots[i]!=0) || (obj && ix<0)){fault(m,0xc8528);return -1;}
        if(obj)f->id[ix]=slots[i];
    }
    memcpy(m->memory+PLAY,ab->play,sizeof(ab->play));
    SB(PLAY+0x11,walk?0:1);SB(PLAY+0x26,walk?2:1);SW(env+0xc0,walk?2:1);
    if(game){
        /* PitchJudge (0x169fae) and DoEvent 0xbba (0x173c7a) mirror the
           current call here. EndOfDefense checks it before reserving a batter. */
        SW(GAME+0x330,ab->play[11]);
        SW(SEED,seed);
        /* A walk skips BattingBall. If a throw survives the last play,
           ExpectBallState (0x97614) returns without inspecting this play.
           Give the dead ball the same initialization as the first walk. */
        if(walk && W(m->ball+0x9b8)==1)call(f,0xb9728,m->ball,0,0);
    }
    if(!walk){
        const uint8_t *variant=m->variants[pattern]+8*order;
        if(game){
            /* CCLGame embeds the batting ball at +0xe8. Keep it separate from
               CBBGGameRun, whose live lineup pointers overlap that buffer. */
            const uint32_t batting=0x620000,ball=batting+0xe8;
            SW(0x1fbad8,batting);
            call(f,0xb9728,ball,0,0);
            call(f,0xaa910,(unsigned)pattern,little(variant),0);
            unsigned count=W(ball+0x9b0);
            if(m->failed || !count || count>150 || count!=W(ball+0x750)){
                fault(m,0xaa910);return -1;
            }
            *flight=(BS2Flight){m->memory+ball+0x48,count,0};
        }
        SW(0x1fbad8,GAME);
        call(f,0x163c0c,(unsigned)pattern,little(variant),0);
        if(!game)SW(SEED,little(variant+4));
    }
    call(f,0xad114,DEFENSE,0,0);SW(0x1fbad8,PITCH);
    f->tick=0;f->finished=0;f->sprite_count=0;
    return m->failed?-1:0;
}
int bs2_field_begin(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned order){
    return begin_play(f,ab,pattern,order,0,0,NULL);
}
int bs2_field_begin_game(BS2LiveField *f,BS2AtBat *ab,int pattern,unsigned *order,
                         uint32_t seed,BS2Flight *flight){
    if(pattern==-1)return begin_play(f,ab,-1,0,seed,1,NULL);
    if(!order || !flight || begin_play(f,ab,pattern,*order,seed,1,flight))return -1;
    *order=(*order+1)%f->machine.counts[pattern];
    return 0;
}
/* Use the four AI records from PreUpdate (0x9ca72). A runner returning
   on a dropped catch is in state 2 (IsAbleUserControl, 0x98b30). During
   a force play, two active runners can briefly report the same base.
   Wait for the defense to resolve that overlap before sending a new key. */
static int defer_runner_input(Machine *m){
    uint32_t ai=W(DEFENSE_STATIC)+0x1608,occupied=0;
    for(unsigned i=0;i<4;i++,ai+=0x6c){
        if(!B(ai+9))continue;
        if(B(PLAY+0x1b) && W(ai+0x28)==2)return 1;
        uint32_t base=W(W(ai+4)+0x8c);
        if(base<1 || base>3)continue;
        if(occupied & (1u<<base))return 1;
        occupied|=1u<<base;
    }
    return 0;
}
/* OnRunnerAI requests another decision at a base via SetPause(1)
   (0x9b57e, 0xcf054). An old direction cannot release that pause. */
static void resume_runners(BS2LiveField *f){
    Machine *m=&f->machine;
    uint32_t ai=W(DEFENSE_STATIC)+0x1608;
    for(unsigned i=0;i<4;i++,ai+=0x6c){
        if(!B(ai+9) || W(ai+0x28)!=0)continue;
        uint32_t runner=W(ai+4),base=W(runner+0x8c);
        if(!B(runner+0x50) || base<1 || base>3)continue;
        /* A manual advance latched at 0x9cb2c survives switching to Auto.
           Confirm that same destination once with its individual key. */
        if(f->runner_mode==BS2_RUN_ADVANCE && B(ai+0x39) && W(runner+0x7c)==base+1)
            bs2_field_runner_control(f,BS2_RUN_FIRST+(int)base);
        else
            bs2_field_runner_control(f,BS2_RUN_AUTO);
        return;
    }
}
/* CBBGGameRun::IsUserAttack, 0x163d98. The batting side is always
   team zero here. Only the field scene uses these controllers. */
int bs2_field_runner_control(BS2LiveField *f,int control){
    /* OnRunnerAI (0x9b62e) maps the original keypad keys to target bases.
       PreUpdate (0x9ca44) handles the two team-wide commands separately. */
    static const int keys[]={-16,0,0x30,'6','2','4','8'};
    if(!f || control<BS2_RUN_RETURN || control>BS2_RUN_HOME)return -1;
    Machine *m=&f->machine;
    f->runner_mode=control;
    if(control==BS2_RUN_AUTO)SW(W(GAME+0x290)+0x10,1);
    f->runner_key=keys[control-BS2_RUN_RETURN];
    return m->failed?-1:0;
}
int bs2_field_runner_mode(const BS2LiveField *f){
    return f->runner_mode;
}
/* A base lookup hides overlapping runners. Expose the manager's own
   ordered records so comparisons can detect a lost runner on any tick. */
int bs2_field_runner_positions(BS2LiveField *f,uint32_t bases[4]){
    if(!f || !bases)return -1;
    Machine *m=&f->machine;
    uint32_t count=W(RM+12);
    if(count>4)return -1;
    for(uint32_t i=0;i<count;i++)bases[i]=W(W(RUNNERS+4*i)+0x8c);
    return m->failed?-1:(int)count;
}
uint32_t bs2_field_seed(BS2LiveField *f){
    Machine *m=&f->machine;
    return W(SEED);
}
/* Keep the APK's integer clipping and endpoint rounding before rasterization. */
static void clip_lines(BS2LiveField *f){
    Machine *m=&f->machine;
    const uint32_t coords=0x618000;
    unsigned visible=0;
    for(unsigned i=0;i<f->line_count && !m->failed;++i){
        BS2TrailLine line=f->lines[i];
        memcpy(m->memory+coords,&line,16);
        m->r[3]=coords+8;
        SW(FIELD_STACK,coords+12);
        if(call(f,0x7ca90,0x615000,coords,coords+4)){
            memcpy(&line,m->memory+coords,16);
            f->lines[visible++]=line;
        }
    }
    f->line_count=visible;
}
int bs2_field_tick(BS2LiveField *f,BS2AtBat *ab){
    if(!f || !ab || f->finished)return -1;
    Machine *m=&f->machine;
    ++f->tick;
    /* Defer only the Windows key. The original AI still makes every move. */
    int send=f->runner_key && !defer_runner_input(m);
    if(f->runner_key)SW(W(GAME+0x290)+0x10,!send);
    if(send)call(f,0xab170,DEFENSE,(uint32_t)f->runner_key,0);
    uint32_t ended=call(f,0xad5b4,DEFENSE,0,0);
    if(send){
        call(f,0xab174,DEFENSE,(uint32_t)f->runner_key,0);
        f->runner_key=0;
    }
    if(!m->failed && !ended && f->runner_mode!=BS2_RUN_AUTO && !f->runner_key){
        /* JudgeProcess marks a dropped catch at 0xabcae. */
        if(!ab->play[0x1b] && B(PLAY+0x1b))bs2_field_runner_control(f,BS2_RUN_AUTO);
        else resume_runners(f);
    }
    if(!m->failed){
        if(B(PLAY+0x142)!=ab->play[0x142])SB(GAME+0x1241,1);
        uint32_t shown=call(f,0x16bc54,GAME,0,0);
        SB(W(ENV)+0xb8,shown!=0);
    }
    f->sprite_count=0;
    /* Draw once per original update. WM_PAINT only consumes these commands. */
    m->r[3]=0;SW(FIELD_STACK,0);
    call(f,0xafc78,MAP,0,0);
    call(f,0xaecf8,MAP,0,0);
    call(f,0xaf840,MAP,0,0);
    call(f,0xaedbc,MAP,0,0);
    f->line_count=0;
    f->alpha=255;
    call(f,0xaf430,MAP,0,0);
    call(f,0xaf104,MAP,0,0);
    call(f,0xaf20c,MAP,0,0);
    call(f,0xaf71c,MAP,0,0);
    clip_lines(f);
    if(m->failed)return -1;
    uint8_t slots[3];
    if(occupants(f,slots))return -1;
    memcpy(ab->play,m->memory+PLAY,sizeof ab->play);
    ab->first_base_slot=slots[0];ab->second_base_slot=slots[1];ab->third_base_slot=slots[2];
    ab->batter_reserved=(uint8_t)B(ATT_ENTRY+0x295);ab->reserved_slot=(uint8_t)B(ATT_ENTRY+0x297);
    if(ended)f->finished=1;
    return ended?(int)W(DEFENSE+0x18):0;
}
int bs2_field_frame(BS2LiveField *f,const BS2MapDraw **commands){
    if(!f || !commands)return -1;
    Machine *m=&f->machine;
    m->draw_count=0;call(f,0xb0a10,MAP,0,0);
    *commands=m->draws;
    return m->failed?-1:(int)m->draw_count;
}

int bs2_field_sprites(const BS2LiveField *f,const BS2FieldSprite **commands){
    if(!f || !commands || f->machine.failed)return -1;
    *commands=f->sprites;
    return (int)f->sprite_count;
}

int bs2_field_lines(const BS2LiveField *f,const BS2TrailLine **lines){
    if(!f || !lines || f->machine.failed)return -1;
    *lines=f->lines;
    return (int)f->line_count;
}
