#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include "profile_store.h"

/* BSP1, little-endian generation, records, CRC32 of all preceding bytes.
   Each record has a byte name length, 32-bit size, name and file bytes.
   Only these fixed host paths are ever opened. */
enum { HEADER=12, TRAILER=4, LIMIT=HEADER+sizeof(BS2Profile)+TRAILER };
struct ProfileStore {
    HANDLE lock;
    wchar_t path[2][MAX_PATH],temp[MAX_PATH];
    int slot;
    uint64_t generation;
    BS2Profile current;
    uint8_t buffer[LIMIT];
};

static uint32_t crc32(const uint8_t *data,size_t length){
    uint32_t crc=UINT32_MAX;
    for(size_t i=0;i<length;i++){
        crc^=data[i];
        for(int j=0;j<8;j++)crc=(crc>>1)^((crc&1)?0xedb88320u:0);
    }
    return ~crc;
}
static int decode(const uint8_t *data,size_t length,BS2Profile *p,uint64_t *generation){
    if(length<HEADER+TRAILER || memcmp(data,"BSP1",4))return 0;
    length-=TRAILER;
    uint32_t check;
    memcpy(&check,data+length,4);
    if(crc32(data,length)!=check)return 0;
    memcpy(generation,data+4,8);
    if(!*generation)return 0;
    memset(p,0,sizeof *p);
    size_t offset=HEADER;
    unsigned count=0;
    while(offset<length){
        if(count>=BS2_SAVE_FILES || length-offset<5)return 0;
        BS2Save *f=&p->files[count];
        unsigned n=data[offset++];
        memcpy(&f->size,data+offset,4);offset+=4;
        if(!n || n>=BS2_PATH_SIZE || f->size>BS2_SAVE_CAPACITY ||
           length-offset<n+f->size || memchr(data+offset,0,n))return 0;
        memcpy(f->name,data+offset,n);offset+=n;
        for(unsigned i=0;i<count;i++)if(!strcmp(p->files[i].name,f->name))return 0;
        memcpy(f->bytes,data+offset,f->size);offset+=f->size;
        count++;
    }
    return 1;
}
static int read_slot(ProfileStore *s,int slot,BS2Profile *scratch){
    HANDLE h=CreateFileW(s->path[slot],GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,0,NULL);
    if(h==INVALID_HANDLE_VALUE)return GetLastError()==ERROR_FILE_NOT_FOUND?STORE_OK:STORE_IO;
    LARGE_INTEGER size;
    int result=STORE_IO;
    if(GetFileSizeEx(h,&size)){
        DWORD n;
        if(size.QuadPart>LIMIT)result=STORE_INVALID;
        else if(ReadFile(h,s->buffer,size.LowPart,&n,NULL) && n==size.LowPart){
            uint64_t gen;
            if(!decode(s->buffer,n,scratch,&gen))result=STORE_INVALID;
            else{
                if(gen>s->generation){
                    s->generation=gen;
                    s->current=*scratch;
                    s->slot=slot;
                }
                result=STORE_OK;
            }
        }
    }
    CloseHandle(h);
    return result;
}
static int acquire(ProfileStore *s){
    wchar_t dir[MAX_PATH],lock[MAX_PATH];
    DWORD n=GetEnvironmentVariableW(L"BS2_PROFILE_DIR",dir,MAX_PATH);
    if(!n && GetLastError()==ERROR_ENVVAR_NOT_FOUND){
        n=GetEnvironmentVariableW(L"LOCALAPPDATA",dir,MAX_PATH);
        if(!n || n+sizeof(L"\\BaseballSuperstarsII")/sizeof(wchar_t)>MAX_PATH)return STORE_IO;
        wcscat_s(dir,MAX_PATH,L"\\BaseballSuperstarsII");
    }
    if(!n || n>=MAX_PATH || wcslen(dir)+16>=MAX_PATH)return STORE_IO;
    if(!CreateDirectoryW(dir,NULL) && GetLastError()!=ERROR_ALREADY_EXISTS)return STORE_IO;
    swprintf_s(lock,MAX_PATH,L"%ls\\profile.lock",dir);
    swprintf_s(s->temp,MAX_PATH,L"%ls\\profile.tmp",dir);
    for(int i=0;i<2;i++)swprintf_s(s->path[i],MAX_PATH,L"%ls\\profile-%d.dat",dir,i);
    s->lock=CreateFileW(lock,GENERIC_WRITE,0,NULL,OPEN_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(s->lock==INVALID_HANDLE_VALUE)return GetLastError()==ERROR_SHARING_VIOLATION?STORE_BUSY:STORE_IO;
    BS2Profile *scratch=malloc(sizeof *scratch);
    if(!scratch)return STORE_IO;
    int a=read_slot(s,0,scratch),b=read_slot(s,1,scratch);
    free(scratch);
    if(a==STORE_IO || b==STORE_IO)return STORE_IO;
    if(a==STORE_INVALID || b==STORE_INVALID)return s->generation?STORE_RECOVERED:STORE_INVALID;
    return STORE_OK;
}
int bs2_store_open(ProfileStore **out){
    *out=NULL;
    ProfileStore *s=calloc(1,sizeof *s);
    if(!s)return STORE_IO;
    s->slot=1;
    int status=acquire(s);
    if(status==STORE_OK || status==STORE_RECOVERED)*out=s;
    else bs2_store_close(s);
    return status;
}
const BS2Profile *bs2_store_current(const ProfileStore *s){return &s->current;}

int bs2_store_commit(ProfileStore *s,const BS2Profile *p){
    if(!s || !p || s->generation==UINT64_MAX)return 0;
    if(!memcmp(&s->current,p,sizeof *p))return 1;
    uint64_t gen=s->generation+1;
    uint8_t *data=s->buffer;
    memcpy(data,"BSP1",4);
    memcpy(data+4,&gen,8);
    DWORD n=HEADER;
    for(unsigned i=0;i<BS2_SAVE_FILES;i++){
        const BS2Save *f=&p->files[i];
        if(!f->name[0]){
            if(f->size)return 0;
            continue;
        }
        size_t len=strnlen(f->name,BS2_PATH_SIZE);
        if(len>=BS2_PATH_SIZE || f->size>BS2_SAVE_CAPACITY)return 0;
        for(unsigned j=0;j<i;j++)if(!strcmp(p->files[j].name,f->name))return 0;
        data[n++]=(uint8_t)len;
        memcpy(data+n,&f->size,4);n+=4;
        memcpy(data+n,f->name,len);n+=(DWORD)len;
        memcpy(data+n,f->bytes,f->size);n+=f->size;
    }
    uint32_t check=crc32(data,n);
    memcpy(data+n,&check,4);n+=4;
    /* An interruption can only leave a stale temp file or one older slot.
       Never truncate a destination in place. */
    int slot=1-s->slot;
    HANDLE h=CreateFileW(s->temp,GENERIC_WRITE,0,NULL,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,NULL);
    if(h==INVALID_HANDLE_VALUE)return 0;
    DWORD written;
    int ok=WriteFile(h,data,n,&written,NULL) && written==n && FlushFileBuffers(h);
    if(!CloseHandle(h))ok=0;
    if(!ok || !MoveFileExW(s->temp,s->path[slot],MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)){
        DeleteFileW(s->temp);
        return 0;
    }
    s->current=*p;
    s->slot=slot;
    s->generation=gen;
    return 1;
}
void bs2_store_close(ProfileStore *s){
    if(s){
        if(s->lock && s->lock!=INVALID_HANDLE_VALUE)CloseHandle(s->lock);
        free(s);
    }
}
