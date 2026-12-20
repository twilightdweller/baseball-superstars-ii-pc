#include "runtime.h"
#include <limits.h>

struct BS2Runtime {
    Machine machine;
    RuntimePlatform *platform;
};
static uint32_t little(const uint8_t *p){uint32_t v;memcpy(&v,p,4);return v;}

/* RTM1 contains relocated data pages. The two reserved header words must
   be zero. All game objects are created by the translated startup code. */
BS2Runtime *runtime_open(const void *image,size_t size,RuntimePlatform *platform){
    const uint8_t *data=image;
    if(!platform || !data || size<20 || memcmp(data,"RTM1",4))return NULL;
    uint32_t pages=little(data+8);
    if(little(data+12) || little(data+16) || pages>(size-20)/260 ||
       20+(size_t)pages*260!=size)return NULL;
    BS2Runtime *f=calloc(1,sizeof *f);
    if(!f)return NULL;
    f->platform=platform;
    Machine *m=&f->machine;
    m->capacity=platform->program?PROGRAM_MEMORY:INITIAL_MEMORY;
    m->memory=calloc(1,m->capacity);
    if(!m->memory){free(f);return NULL;}
    m->heap=little(data+4);
    for(size_t pos=20;pos<size;pos+=260){
        uint32_t a=little(data+pos);
        if(!valid(m,a,256))goto invalid;
        memcpy(m->memory+a,data+pos+4,256);
    }
    if(m->heap<0x1000 || m->heap>=0xc00000)goto invalid;
    return f;
invalid:
    runtime_close(f);return NULL;
}
void runtime_close(BS2Runtime *f){if(f){free(f->machine.memory);free(f);}}
uint32_t runtime_fault(BS2Runtime *f,uint32_t *address){
    if(!f)return 1;if(address)*address=f->machine.address;return f->machine.failed;
}
static uint32_t quotient(uint32_t a,uint32_t b){
    if(!b)return 0;
    return (uint32_t)((int64_t)(int32_t)a/(int32_t)b);
}
uint32_t runtime_alloc(Machine *m,uint32_t bytes){
    uint32_t size=bytes?(bytes+7)&~7u:8;
    /* Keep the stack and return sentinel outside the heap. A full program
       has a second allocation region for the touch interface and scenes. */
    if(m->capacity>INITIAL_MEMORY && m->heap<INITIAL_MEMORY &&
       (m->heap>=0xc00000 || size>=0xc00000-m->heap))m->heap=INITIAL_MEMORY;
    uint32_t end=m->heap>=INITIAL_MEMORY?m->capacity:0xc00000;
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
static int service(BS2Runtime *f){
    Machine *m=&f->machine;
    uint32_t *r=m->r,a=r[0],b=r[1],n=r[2],pc=m->pc;
    if(runtime_service(m,f->platform)){
        m->pc=r[14]&~1u;return 1;
    }
    switch(pc){
    case 0x77784:case 0x7764c:
        if(valid(m,a,n) && valid(m,b,n))memmove(m->memory+a,m->memory+b,n);
        break;
    case 0x77850:if(valid(m,a,n))memset(m->memory+a,b&255,n);break;
    /* Only the isolated roster test needs a temporary allocator. The
       complete program runs these allocator routines in translated code. */
    case 0x189af8:case 0x18d294:
        if(f->platform->program)return 0;
        break;
    case 0x189b18:case 0x18d2a4:case 0x18d2ac:
        if(f->platform->program)return 0;
        r[0]=runtime_alloc(m,a);break;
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
    default:return 0;
    }
    m->pc=r[14]&~1u;return 1;
}
Machine *runtime_machine(BS2Runtime *f){return &f->machine;}
uint32_t runtime_enter(BS2Runtime *f,uint32_t pc,uint32_t stop,uint32_t a,uint32_t b,uint32_t c){
    Machine *m=&f->machine;
    m->pc=pc;m->r[0]=a;m->r[1]=b;m->r[2]=c;m->r[13]=GUEST_STACK;m->r[14]=GUEST_RETURN+1;
    return runtime_resume(f,stop);
}
uint32_t runtime_resume(BS2Runtime *f,uint32_t stop){
    Machine *m=&f->machine;
    m->stop=stop;
    m->remaining=m->pc==0x1876b8?90000000:6000000;
    while(!m->failed && m->pc!=stop){
        if(!m->remaining || m->pc==GUEST_RETURN){fault(m,m->pc);break;}
        --m->remaining;
        if(!service(f))runtime_dispatch(m);
    }
    return m->r[0];
}
