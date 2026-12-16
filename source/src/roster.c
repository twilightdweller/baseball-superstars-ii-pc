#include "roster.h"

static int valid_table(const RuntimeResource *file){
    static const struct {const char *name;unsigned width,columns,rows;} expected[]={
        {"TEAM",12,6,20},{"PITCHER",52,27,160},{"BATTER",44,26,240},
        {"ACE_PIT",52,27,5},{"ACE_BAT",44,26,5}
    };
    if(!file->path || !file->data || strncmp(file->path,"data/",5))return 0;
    const char *path=file->path+5;
    if(!strncmp(path,"kor/",4))path+=4;
    if(strncmp(path,"Xls",3))return 0;
    path+=3;
    for(unsigned i=0;i<sizeof expected/sizeof *expected;i++){
        size_t n=strlen(expected[i].name);
        if(strncmp(path,expected[i].name,n) || strcmp(path+n,"_DATA.zt1"))continue;
        unsigned width=expected[i].width,cols=expected[i].columns,rows=expected[i].rows;
        const uint8_t *p=file->data;
        return file->size==10+cols+width*rows && !memcmp(p,"GXL\1",4) &&
               (p[4]+256u*p[5])==width && (p[6]+256u*p[7])==cols && (p[8]+256u*p[9])==rows;
    }
    return 0;
}

static int load(BS2LiveField *ctx,RuntimePlatform *platform,void *output){
    Machine *m=runtime_machine(ctx);
    /* Imported stack guard, followed by CBBGDataMgr::CBBGDataMgr. */
    uint32_t guard=runtime_alloc(m,4),manager=runtime_alloc(m,0x1110);
    if(m->failed)return -1;
    SW(0x1eb8e8,guard);
    SW(guard,(uint32_t)(uintptr_t)m);
    call(ctx,0x181d84,manager,0,0);
    if(m->failed || W(0x1fb7e0)!=manager || W(manager+0x10e4))return -1;
    /* CBBGDataMgr::Initialization with no prior option allocation. */
    m->r[5]=manager;
    runtime_enter(ctx,0x1832bc,0x1832d6,0,0,0);
    uint32_t options=W(manager+0x10e4);
    if(m->failed || m->r[13]!=FIELD_STACK || !valid(m,options,0x7af8))return -1;
    /* Test both resource languages at the boundary before LoadDataFromRes.
       The boot-time clear leaves the first load in language zero. */
    SW(options+72,platform->locale);
    runtime_enter(ctx,0x1832d6,0x1832ee,0,0,0);
    if(m->failed || m->r[13]!=FIELD_STACK || platform->loads!=5)return -1;
    memcpy(output,m->memory+options+0x1744,BS2_ROSTER_SIZE);
    return 0;
}

int bs2_load_rosters(const void *image,size_t size,unsigned language,
                     const RuntimeResource *files,unsigned count,void *output,size_t capacity){
    if(!files || count<5 || count>10 || language>1 || !output || capacity<BS2_ROSTER_SIZE)return -1;
    for(unsigned i=0;i<count;i++){
        if(!valid_table(&files[i]))return -1;
        for(unsigned j=0;j<i;j++)if(!strcmp(files[i].path,files[j].path))return -1;
    }
    RuntimePlatform platform={.files=files,.count=count,.locale=language};
    BS2LiveField *ctx=runtime_open(image,size,&platform);
    if(!ctx)return -1;
    int result=load(ctx,&platform,output);
    bs2_field_close(ctx);
    return result;
}

_Static_assert(0x1744+BS2_TEAMS*BS2_TEAM_SIZE==0x7914,"standard teams");
_Static_assert(0x1744+BS2_ROSTER_SIZE==0x7af4,"ace player pools");
