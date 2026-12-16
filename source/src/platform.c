#include "runtime.h"

/* Host services used by the first data manager initialization. Memory owned by
   this short-lived runtime is released together when the caller closes it. */
static const char *guest_string(Machine *m,uint32_t a){
    if(!valid(m,a,1) || !memchr(m->memory+a,0,m->capacity-a)){
        fault(m,m->pc);return NULL;
    }
    return (const char *)m->memory+a;
}
static uint32_t resource(Machine *m,RuntimePlatform *platform,uint32_t name,uint32_t length){
    const char *path=guest_string(m,name);
    if(!path || !valid(m,length,4))return 0;
    for(unsigned i=0;i<platform->count;i++){
        const RuntimeResource *file=&platform->files[i];
        if(strcmp(path,file->path))continue;
        uint32_t dst=runtime_alloc(m,file->size);
        if(!dst)return 0;
        memcpy(m->memory+dst,file->data,file->size);
        SW(length,file->size);
        platform->loads++;
        return dst;
    }
    SW(length,0);
    return 0;
}

int runtime_service(Machine *m,RuntimePlatform *platform){
    uint32_t *r=m->r;
    if(platform->program && program_service(m,platform))return 1;
    switch(m->pc){
    case 0x77990:r[0]=platform->locale;break; /* getLocaleID */
    case 0x189978:r[0]=UINT32_MAX;break; /* No Android system property. */
    case 0x189b8c:break; /* MC_knlPrintk */
    case 0x87e90:case 0x87df8:case 0x18b72c:return !platform->program;
    case 0x8f348:
        if(platform->program)return 0; /* Boot uses the original decompression. */
        r[0]=resource(m,platform,r[0],r[1]);break;
    case 0x778e0:{
        const char *a=guest_string(m,r[0]),*b=guest_string(m,r[1]);
        if(a && b)r[0]=(uint32_t)strcmp(a,b);
        break;
    }
    case 0x777cc:fault(m,m->pc);break;
    default:return 0;
    }
    return 1;
}

/* NativeInitWithBufferSize takes width and height after two unused JNI
   arguments. The original event dispatch selects EvAppStart through the
   frame's vtable. Leave its caller's stack intact at that entry point. */
int runtime_start(BS2LiveField *context,uint32_t width,uint32_t height){
    if(!context || !width || !height)return -1;
    Machine *m=runtime_machine(context);
    if(m->failed || W(0x2fd220))return -1;
    m->r[3]=height;
    runtime_enter(context,0x1860a8,0x134194,0,0,width);
    uint32_t frame=W(0x2fd220);
    if(m->failed || !frame || m->r[0]!=frame || m->r[1]!=0xa000 ||
       W(frame+100)!=width || W(frame+104)!=height)return -1;
    return m->failed?-1:0;
}
