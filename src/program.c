#include "program.h"
#include "points.h"
#include <stdio.h>
#include <time.h>

/* Reserved addresses in the clean RTM1 image. The library ends below
   0x300000. The prepared field uses a separate address space. */
enum { GUARD=0x380000, ERRNO_WORD=0x380010, CALENDAR=0x381000, FILE_BASE=0x382000, HEAP=0x400000,
       MAX_BLOCKS=32768, MAX_STREAMS=8 };
typedef struct { uint32_t ptr,size,released; } Block;
typedef struct { BS2Save *file; uint32_t pos; int writable; } Stream;
struct BS2Program {
    BS2Runtime *context;
    RuntimePlatform platform;
    BS2Profile profile;
    Stream streams[MAX_STREAMS];
    Block blocks[MAX_BLOCKS];
    unsigned allocated,sequence,speed,ui,reads,writes,width,height;
    uint32_t upload,local_item;
    int resized,drawn,offline_request;
    const PointButton *pressed;
    uint64_t ms,revision;
    uint64_t deadline;
    uint32_t timer_id,timer_stamp;
    int started;
    BS2Sound sound;
    void *sound_user;
    uint8_t visited[PROGRAM_COVERAGE_SIZE];
#ifdef BS2_TEST
    uint8_t omit_pixels[PROGRAM_COVERAGE_SIZE];
#endif
};

#ifdef BS2_TEST
/* Long input tests can omit pixel writes. The mask belongs to this one
   program and is empty for the normal ARM comparisons. */
int bs2_test_raster_mask(BS2Program *p,const uint8_t *mask,size_t bytes){
    if(!p || bytes!=sizeof p->omit_pixels)return -1;
    if(mask)memcpy(p->omit_pixels,mask,bytes);
    else memset(p->omit_pixels,0,bytes);
    return 0;
}
#endif

/* Gcx and the C++ allocation routines execute in translated code. Only the
   underlying libc allocation uses this deterministic exact-size free list. */
static uint32_t allocate(Machine *m,BS2Program *p,uint32_t n){
    uint32_t size=n?(n+7)&~7u:8;
    Block *reuse=NULL;
    for(unsigned i=0;i<p->allocated;i++){
        Block *b=&p->blocks[i];
        if(b->size==size && b->released && (!reuse || b->released>reuse->released))reuse=b;
    }
    if(reuse){reuse->released=0;return reuse->ptr;}
    if(size<n || p->allocated==MAX_BLOCKS){fault(m,m->pc);return 0;}
    uint32_t ptr=runtime_alloc(m,size);
    p->blocks[p->allocated++]=(Block){ptr,size,0};
    return ptr;
}
static void release(Machine *m,BS2Program *p,uint32_t ptr){
    if(!ptr)return;
    for(unsigned i=0;i<p->allocated;i++){
        Block *b=&p->blocks[i];
        if(b->ptr==ptr && !b->released){b->released=++p->sequence;return;}
    }
    m->address=ptr;
    fault(m,m->pc);
}

static const char *string_at(Machine *m,uint32_t address){
    if(valid(m,address,1) && memchr(m->memory+address,0,m->capacity-address))
        return (const char *)m->memory+address;
    fault(m,m->pc);
    return "";
}
static void copy_string(Machine *m,uint32_t dst,const char *src){
    uint32_t count=(uint32_t)strlen(src)+1;
    if(valid(m,dst,count))memmove(m->memory+dst,src,count);
}
static const RuntimeResource *asset(RuntimePlatform *platform,const char *name){
    for(unsigned i=0;i<platform->count;i++){
        const RuntimeResource *f=&platform->files[i];
        if(!strcmp(f->path,name))return f;
    }
    return NULL;
}
static BS2Save *lookup(BS2Program *p,const char *name){
    for(unsigned i=0;i<BS2_SAVE_FILES;i++)
        if(!strcmp(p->profile.files[i].name,name))return &p->profile.files[i];
    return NULL;
}
static uint32_t open_file(Machine *m,BS2Program *p,const char *name,const char *mode){
    int write=!strcmp(mode,"w+") || !strcmp(mode,"w");
    if(!write && strcmp(mode,"r")){fault(m,m->pc);return 0;}
    if(!*name || strlen(name)>=BS2_PATH_SIZE)return 0;
    BS2Save *f=lookup(p,name);
    if(write){
        if(!f)f=lookup(p,"");
        if(!f){fault(m,m->pc);return 0;}
        memset(f,0,sizeof *f);
        memcpy(f->name,name,strlen(name)+1);
    }
    if(!f)return 0;
    for(unsigned i=0;i<MAX_STREAMS;i++)if(!p->streams[i].file){
        p->streams[i]=(Stream){f,0,write};
        return FILE_BASE+i*128;
    }
    fault(m,m->pc);
    return 0;
}
/* The UI replaces closed files when it resets the touch controls. All
   names are private to this profile, including paths supplied by the APK. */
static uint32_t change_file(Machine *m,BS2Program *p,const char *name,const char *to){
    BS2Save *src=*name?lookup(p,name):NULL;
    if(!src || (to && (!*to || strlen(to)>=BS2_PATH_SIZE)))return UINT32_MAX;
    BS2Save *dst=to?lookup(p,to):NULL;
    if(dst==src)return 0;
    for(unsigned i=0;i<MAX_STREAMS;i++){
        BS2Save *open=p->streams[i].file;
        if(open && (open==src || open==dst)){fault(m,m->pc);return UINT32_MAX;}
    }
    if(dst)memset(dst,0,sizeof *dst);
    if(to){
        memset(src->name,0,sizeof src->name);
        memcpy(src->name,to,strlen(to)+1);
    }else memset(src,0,sizeof *src);
    p->revision++;
    return 0;
}
static Stream *stream(Machine *m,BS2Program *p,uint32_t ptr){
    unsigned offset=ptr-FILE_BASE;
    if(offset>=MAX_STREAMS*128 || offset%128 || !p->streams[offset/128].file){
        fault(m,m->pc);return NULL;
    }
    return &p->streams[offset/128];
}
static uint32_t transfer(Machine *m,BS2Program *p,int write){
    uint32_t *r=m->r,unit=r[1],count=r[2];
    Stream *s=stream(m,p,r[3]);
    if(!s || !unit || !count)return 0;
    if(count>UINT32_MAX/unit){fault(m,m->pc);return 0;}
    uint32_t n=unit*count;
    BS2Save *f=s->file;
    if(write && (!s->writable || n>BS2_SAVE_CAPACITY-s->pos)){fault(m,m->pc);return 0;}
    if(!write && n>f->size-s->pos)n=f->size-s->pos;
    if(!valid(m,r[0],n))return 0;
    if(write){
        memcpy(f->bytes+s->pos,m->memory+r[0],n);
        p->writes++;
    }else{
        memcpy(m->memory+r[0],f->bytes+s->pos,n);
        p->reads++;
    }
    s->pos+=n;
    if(write && s->pos>f->size)f->size=s->pos;
    return n/unit;
}

static uint32_t calendar(Machine *m,uint32_t addr){
    __time64_t seconds=W(addr);
    struct tm t;
    if(_gmtime64_s(&t,&seconds)){fault(m,m->pc);return 0;}
    int fields[]={t.tm_sec,t.tm_min,t.tm_hour,t.tm_mday,t.tm_mon,t.tm_year,t.tm_wday,t.tm_yday,0};
    memcpy(m->memory+CALENDAR,fields,sizeof fields);
    return CALENDAR;
}
/* MC_knlSprintk passes a guest va_list. Never pass a guest format or
   guest pointer directly to the Windows CRT. */
static uint32_t format_text(Machine *m,uint32_t out,const char *format,uint32_t args){
    char buffer[1024];
    size_t used=0;
    while(*format){
        if(used>=sizeof buffer-1)goto invalid;
        if(*format!='%'){buffer[used++]=*format++;continue;}
        format++;
        if(*format=='%'){buffer[used++]=*format++;continue;}
        int zero=*format=='0',width=0;
        while(*format>='0' && *format<='9'){
            width=width*10+(*format++-'0');
            if(width>64)goto invalid;
        }
        if(!valid(m,args,4))return 0;
        uint32_t word=W(args);
        args+=4;
        size_t left=sizeof buffer-used;
        int n;
        switch(*format++){
        case 'd':
            n=snprintf(buffer+used,left,zero?"%0*d":"%*d",width,(int32_t)word);
            break;
        case 's':
            n=snprintf(buffer+used,left,"%*s",width,string_at(m,word));
            break;
        default:goto invalid;
        }
        if(n<0 || (size_t)n>=left || m->failed)goto invalid;
        used+=(size_t)n;
    }
    buffer[used]=0;
    copy_string(m,out,buffer);
    return (uint32_t)used;
invalid:
    fault(m,m->pc);
    return 0;
}

int program_service(Machine *m,RuntimePlatform *platform){
    BS2Program *p=platform->program;
    uint32_t *r=m->r,pc=m->pc,a=r[0],b=r[1],n=r[2];
    if(pc<16*PROGRAM_COVERAGE_SIZE)p->visited[pc>>4]|=(uint8_t)(1u<<((pc>>1)&7));
#ifdef BS2_TEST
    if(pc<16*PROGRAM_COVERAGE_SIZE && (p->omit_pixels[pc>>4]&(1u<<((pc>>1)&7))))return 1;
#endif
    switch(pc){
    case 0x776dc:r[0]=allocate(m,p,a);break;
    case 0x7791c:release(m,p,a);break;
    /* The translated game has one execution thread. ARM C++ checks bit
       zero before initializing a local static, e.g. ScreenZoomBlur's table. */
    case 0x77838:r[0]=!(W(a)&1u);break;  /* __cxa_guard_acquire */
    case 0x776c4:SW(a,1);break;          /* __cxa_guard_release */
    case 0x77718:r[0]=(uint32_t)strlen(string_at(m,a));break;
    case 0x77958:copy_string(m,a,string_at(m,b));break;
    case 0x7782c:case 0x777a8:{ /* strncpy / strncat in the on-screen name editor */
        if(!n || !valid(m,b,1))break;
        size_t limit=m->capacity-b;
        size_t len=strnlen((const char *)m->memory+b,n<limit?n:limit);
        if(len==limit && n>limit){fault(m,pc);break;}
        uint32_t dst=a,bytes=n;
        if(pc==0x777a8){
            dst+=(uint32_t)strlen(string_at(m,a));
            bytes=(uint32_t)len+1;
        }
        if(m->failed || !valid(m,dst,bytes))break;
        memmove(m->memory+dst,m->memory+b,len);
        memset(m->memory+dst+len,0,bytes-len);
        break;
    }
    case 0x776b8:copy_string(m,a+(uint32_t)strlen(string_at(m,a)),string_at(m,b));break;
    case 0x776e8:{
        int order=strncmp(string_at(m,a),string_at(m,b),n);
        r[0]=(uint32_t)((order>0)-(order<0));break;
    }
    case 0x77928:case 0x778d4:{
        const char *base=string_at(m,a);
        const char *found=pc==0x77928?strchr(base,(int)(b&255)):strstr(base,string_at(m,b));
        r[0]=found?a+(uint32_t)(found-base):0;break;
    }
    case 0x776ac:SW(a,(uint32_t)(p->ms/1000));SW(a+4,(uint32_t)(p->ms%1000)*1000);r[0]=0;break;
    case 0x777e4:r[0]=(uint32_t)(p->ms/1000);if(a)SW(a,r[0]);break;
    case 0x77808:r[0]=calendar(m,a);break;
    /* This host is offline. Let the original network controller handle
       socket failure. No ID, roster or other guest data leaves the process. */
    case 0x1879ac:r[0]=UINT32_MAX;break; /* Natives.isNetAvailable */
    case 0x187968:p->offline_request=1;r[0]=UINT32_MAX;break; /* netConnect */
    case 0x77898:p->offline_request=1;SW(ERRNO_WORD,101);r[0]=UINT32_MAX;break; /* ENETUNREACH */
    case 0x778ec:r[0]=ERRNO_WORD;break;
    case 0x777c0:r[0]=format_text(m,a,string_at(m,b),n);break;
    case 0x187a44:case 0x187ebc:{
        const RuntimeResource *f=asset(platform,string_at(m,a));
        /* The supported boot uses a complete archive. Refuse incomplete
           input before the game can persist fallback team or UI data. */
        if(!f && !p->started){fault(m,pc);break;}
        if(pc==0x187ebc){
            if(!f || f->size!=n || !valid(m,b,n)){fault(m,pc);break;}
            memcpy(m->memory+b,f->data,n);
            platform->loads++;
        }
        r[0]=f?f->size:0;break;
    }
    case 0x188574:copy_string(m,b,string_at(m,a));r[0]=1;break;
    case 0x7776c:r[0]=lookup(p,string_at(m,a))?0:UINT32_MAX;break;
    case 0x77730:{
        BS2Save *f=lookup(p,string_at(m,a));
        if(!f){r[0]=UINT32_MAX;break;}
        if(!valid(m,b,104))break;
        memset(m->memory+b,0,104);
        SW(b+16,0x8180);SW(b+48,f->size);r[0]=0;break;
    }
    case 0x777b4:r[0]=open_file(m,p,string_at(m,a),string_at(m,b));break;
    case 0x77844:r[0]=change_file(m,p,string_at(m,a),NULL);break;
    case 0x778c8:r[0]=change_file(m,p,string_at(m,a),string_at(m,b));break;
    case 0x77790:{
        Stream *s=stream(m,p,a);
        if(s){
            if(s->writable)p->revision++;
            s->file=NULL;
        }
        r[0]=0;break;
    }
    case 0x77634:case 0x7779c:r[0]=transfer(m,p,pc==0x77634);break;
    case 0x186aa8:p->speed=a;r[0]=0;break;
    case 0x103f9c:{ /* DrawPaidItemShop, English Windows build */
        /* DrawItemList assembles each price from a four-byte prefix and a
           shared suffix. Keep the original font, alignment and descriptions. */
        static const char prices[12]="Free" "Free";
        if(W(0x10337c)){
            memcpy(m->memory+0x103374,prices,sizeof prices);
            copy_string(m,0x1cce88,"!CItem unlocked.");
            copy_string(m,0x1cce48,"Item already unlocked.");
        }
        return 0;
    }
    case 0x14610a:case 0x13b69e:
        /* A touch selected another valid icon. Use the same activation key
           as a tap on the current icon, including the ownership checks. */
        SW(r[5]+48,(uint32_t)-5);
        return 0;
    case 0x1198a4: /* ModeUiMgr::RunBuyPaidItem -> SendBuyItemLog */
        if(r[14]!=0xfb391)return 0;
        /* The controller already checked ownership and mapped the slot to
           an item. Return through its epilogue without opening Android UI 9. */
        p->local_item=b>=5 && b<=14?b:0;
        r[14]=0xfb3ab;
        break;
    case 0x1460f2: /* My League, returning from CheckPaidItem */
    case 0x13b686: /* Season */
        if(!p->local_item)return 0;
        /* Continue in this same handler at the local apply and popup path
           (key 97). No transaction, network request or deferred input. */
        if(W(W(r[5]+96)+340)!=p->local_item){fault(m,pc);break;}
        p->local_item=0;
        r[14]=pc==0x1460f2?0x1460b1:0x13b645;
        break;
    case 0x1880f8:
        if(p->ui!=a)p->pressed=NULL;
        p->ui=a;r[0]=0;break;
    case 0x187144: /* NexusGLActivity.OnAsyncTimerSet(delay, id, stamp) */
        p->deadline=p->ms+a;
        p->timer_id=b;p->timer_stamp=n;
        r[0]=0;break;
    /* The original software renderer uploads a full RGB565 screen. Capture
       that buffer before texture filtering, scaling or Android composition. */
    case 0x187530:r[0]=0;break;  /* nearest texture filtering */
    case 0x187010:r[0]=0;break;  /* androidVibrator has no mouse equivalent */
    case 0x18709c:
        if(p->sound)p->sound(p->sound_user,(int)a,b,n);
        r[0]=0;break;
    case 0x187058:
        if(p->sound)p->sound(p->sound_user,BS2_SOUND_STOP,0,0);
        r[0]=0;break;
    case 0x186b78:case 0x186ef4:case 0x186f38:case 0x186f7c:case 0x1870fc:
        r[0]=0;break;  /* loading dialog and Android event notifications */
    case 0x7794c:
        if(a!=1)fault(m,pc);
        else SW(b,1);
        break;
    case 0x778b0:{
        uint32_t sp=r[13];
        if(!valid(m,sp,20) || a!=0xde1 || b || n || r[3] ||
           W(sp)!=480 || W(sp+4)!=320 || W(sp+8)!=0x1907 || W(sp+12)!=0x8363 ||
           p->upload || !valid(m,W(sp+16),480*320*2)){fault(m,pc);break;}
        p->upload=W(sp+16);break;
    }
    case 0x77874:
        if(a!=4 || b || n!=6 || !p->upload || p->drawn)fault(m,pc);
        else p->drawn=1;
        break;
    /* GLES state has no effect on the bytes passed to glTexSubImage2D. */
    case 0x77610:case 0x7761c:case 0x77628:case 0x77640:case 0x77664:
    case 0x77670:case 0x77688:case 0x776d0:case 0x77724:case 0x77754:
    case 0x77778:case 0x777d8:case 0x777f0:case 0x77820:case 0x7785c:
    case 0x77868:case 0x778f8:case 0x77904:case 0x77934:break;
    default:return 0;
    }
    return 1;
}

BS2Program *bs2_program_open(const void *image,size_t size,const RuntimeResource *files,
                            unsigned count,unsigned locale,uint64_t ms,const BS2Profile *initial){
    if(!files || !count || locale>1 || ms/1000>INT32_MAX)return NULL;
    for(unsigned i=0;i<count;i++)
        if(!files[i].path || !files[i].data || !files[i].size)return NULL;
    if(initial)for(unsigned i=0;i<BS2_SAVE_FILES;i++){
        const BS2Save *f=&initial->files[i];
        if(f->size>BS2_SAVE_CAPACITY || !memchr(f->name,0,sizeof f->name) ||
           (f->size && !f->name[0]))return NULL;
        for(unsigned j=0;f->name[0] && j<i;j++)
            if(!strcmp(f->name,initial->files[j].name))return NULL;
    }
    BS2Program *p=calloc(1,sizeof *p);
    if(!p)return NULL;
    p->ms=ms;
    p->platform=(RuntimePlatform){files,count,locale,0,p};
    if(initial)p->profile=*initial;
    p->context=runtime_open(image,size,&p->platform);
    if(!p->context){free(p);return NULL;}
    Machine *m=runtime_machine(p->context);
    m->coverage=p->visited;
    m->heap=HEAP;
    SW(0x1eb8e8,GUARD);SW(GUARD,0x13572468);
    return p;
}
void bs2_program_set_sound(BS2Program *p,BS2Sound sound,void *user){
    if(p){p->sound=sound;p->sound_user=user;}
}
int bs2_program_start(BS2Program *p,unsigned width,unsigned height){
    if(!p || p->started || runtime_start(p->context,width,height))return -1;
    Machine *m=runtime_machine(p->context);
    runtime_resume(p->context,GUEST_RETURN);
    if(m->failed || m->r[13]!=GUEST_STACK || m->r[0]!=1)return -1;
    for(unsigned i=0;i<MAX_STREAMS;i++)if(p->streams[i].file)return -1;
    p->width=width;p->height=height;p->started=1;
    return 0;
}
/* Deliver Android callbacks between JNI calls, never from within the
   translated renderer. The game validates the timer's cancellation stamp. */
static int dismiss_overlay(BS2Program *p,Machine *m,unsigned reply){
    p->ui=14;
    m->r[3]=reply;
    SW(GUEST_STACK,0);SW(GUEST_STACK+4,0);
    call(p->context,0x186030,0,0,41);
    return !m->failed && m->r[13]==GUEST_STACK;
}
static int callbacks(BS2Program *p,Machine *m){
    if(p->ui==36 || p->ui==37){
        /* ReplyComponent's second button declines the Android store review.
           Leaving this invisible overlay active blocks all management taps. */
        if(!dismiss_overlay(p,m,2))return 0;
    }
    if(p->deadline && p->ms>=p->deadline){
        p->deadline=0;
        m->r[3]=p->timer_stamp;
        call(p->context,0x186018,0,0,p->timer_id);
        if(m->failed || m->r[13]!=GUEST_STACK)return 0;
    }
    return 1;
}
int bs2_program_render(BS2Program *p,uint64_t ms,uint16_t *pixels,size_t count){
    if(!p || !p->started || !pixels || count<480*320 || p->width!=480 || p->height!=320 ||
       ms<p->ms || ms/1000>INT32_MAX)return -1;
    Machine *m=runtime_machine(p->context);
    if(m->failed)return -1;
    p->ms=ms;
    if(!callbacks(p,m))return -1;
    if(!p->resized){
        m->r[3]=p->height;
        call(p->context,0x1862d4,0,0,p->width); /* NativeInitDeviceInfo */
        if(m->failed || m->r[13]!=GUEST_STACK)return -1;
        m->r[3]=p->height;
        call(p->context,0x1867a8,0,0,p->width); /* NativeResize */
        if(m->failed || m->r[13]!=GUEST_STACK)return -1;
        p->resized=1;
    }
    p->upload=0;p->drawn=0;
    call(p->context,0x1876b8,0,0,0); /* NativeRender */
    if(m->failed || m->r[13]!=GUEST_STACK || !p->drawn || !p->upload)return -1;
    memcpy(pixels,m->memory+p->upload,480*320*2);
    if(points_open(p->ui))points_draw(pixels,p->pressed,p->ui);
    return 0;
}
/* A local grant uses the game's balance cap and option serializer. No
   purchase request, receipt, or network event is involved. */
static int points_touch(BS2Program *p,Machine *m,unsigned event,unsigned x,unsigned y){
    const PointButton *button=points_hit(x,y);
    if(event==BS2_TOUCH_DOWN){p->pressed=button;return 0;}
    if(!button || button!=p->pressed){p->pressed=NULL;return 0;}
    if(event!=BS2_TOUCH_UP)return 0;
    p->pressed=NULL;
    unsigned reply=p->ui>=34?3:2;
    if(button->amount){
        uint32_t manager=W(0x1fb7e0);
        if(!manager)return -1;
        uint32_t options=call(p->context,0x17ee70,manager,0,0); /* GetOption */
        if(!options || m->failed || m->r[13]!=GUEST_STACK)return -1;
        call(p->context,0xd56b8,options,button->amount,0); /* AddGPoint */
        if(m->failed || m->r[13]!=GUEST_STACK)return -1;
        if(call(p->context,0x1828c0,manager,0,0)!=1 || m->failed ||
           m->r[13]!=GUEST_STACK)return -1; /* SaveOption */
    }
    /* Dismiss like the original component's Back button. The main-menu
       shop and the balance shortcut return to different controllers. */
    return dismiss_overlay(p,m,reply)?0:-1;
}
/* UIFullTouch passes (event, x, y, pointerID) through the renderer queue.
   The last two arguments follow the JNI pair and r2/r3 on the guest stack. */
int bs2_program_touch(BS2Program *p,unsigned event,unsigned x,unsigned y){
    if(!p || !p->resized || event<BS2_TOUCH_DOWN || event>BS2_TOUCH_MOVE ||
       x>=p->width || y>=p->height)return -1;
    Machine *m=runtime_machine(p->context);
    if(m->failed)return -1;
    if(points_open(p->ui))return points_touch(p,m,event,x,y);
    m->r[3]=x;
    SW(GUEST_STACK,y);
    SW(GUEST_STACK+4,0);
    call(p->context,0x186030,0,0,event);
    return m->failed || m->r[13]!=GUEST_STACK?-1:0;
}
int bs2_program_save(const BS2Program *p,BS2Profile *out){
    if(!p || !p->started || !out || runtime_machine(p->context)->failed)return -1;
    for(unsigned i=0;i<MAX_STREAMS;i++)
        if(p->streams[i].file && p->streams[i].writable)return 1;
    *out=p->profile;
    return 0;
}
uint64_t program_revision(const BS2Program *p){return p->revision;}
int program_offline_request(const BS2Program *p){return p->offline_request;}
void bs2_program_close(BS2Program *p){if(p){runtime_close(p->context);free(p);}}
BS2Runtime *program_context(BS2Program *p){return p->context;}
unsigned program_reads(const BS2Program *p){return p->platform.loads;}
unsigned program_save_reads(const BS2Program *p){return p->reads;}
unsigned program_save_writes(const BS2Program *p){return p->writes;}
unsigned program_speed(const BS2Program *p){return p->speed;}
unsigned program_ui(const BS2Program *p){return p->ui;}
const uint8_t *program_visited(const BS2Program *p){return p->visited;}
