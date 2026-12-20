#ifndef BS2_MACHINE_H
#define BS2_MACHINE_H
/* Private ABI for the game routines translated during the APK build. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { INITIAL_MEMORY=0x1000000, PROGRAM_MEMORY=0x4000000,
       GUEST_STACK=0xd00000, GUEST_RETURN=0xe00000 };
typedef struct {
    uint32_t r[16],pc,failed,address,n,z,c,v,heap;
    uint8_t *memory;
    uint32_t capacity;
    uint32_t remaining,stop;
    uint8_t *coverage;
} Machine;
static inline void fault(Machine *m, uint32_t pc){if(!m->failed)m->failed=pc?pc:1;}
static inline int valid(Machine *m,uint32_t a,uint32_t bytes){
    if(a>=4096 && a<m->capacity && bytes<=m->capacity-a)return 1;
    if(!m->failed){m->address=a;fault(m,m->pc);}return 0;
}
static inline uint32_t read_mem(Machine *m,uint32_t a,unsigned n){
    uint32_t v=0;if(valid(m,a,n))memcpy(&v,m->memory+a,n);return v;
}
static inline void write_mem(Machine *m,uint32_t a,uint32_t value,unsigned n){
    if(valid(m,a,n))memcpy(m->memory+a,&value,n);
}
#define W(a) read_mem(m,(a),4)
#define H(a) read_mem(m,(a),2)
#define B(a) read_mem(m,(a),1)
#define SW(a,v) write_mem(m,(a),(v),4)
#define SH(a,v) write_mem(m,(a),(v),2)
#define SB(a,v) write_mem(m,(a),(v),1)
#define J(a) do{m->pc=(a)&~1u;return;}while(0)
/* A direct jump inside a translated loop has the same budget, stop and
   coverage semantics as returning to the outer dispatcher. */
#define LOCAL_JUMP(a) do { \
    m->pc=(a); \
    if(m->failed || m->pc==m->stop || !m->remaining)return; \
    --m->remaining; \
    if(m->coverage)m->coverage[(a)>>4]|=(uint8_t)(1u<<(((a)>>1)&7)); \
    goto target_##a; \
} while(0)
static inline uint32_t nz(Machine *m,uint32_t v){m->z=!v;m->n=v>>31;return v;}
static inline uint32_t add(Machine *m,uint32_t a,uint32_t b,uint32_t c){
    uint64_t s=(uint64_t)a+b+c;
    uint32_t v=(uint32_t)s;m->c=(uint32_t)(s>>32);m->v=(~(a^b)&(a^v))>>31;return nz(m,v);
}
static inline uint32_t sub(Machine *m,uint32_t a,uint32_t b,uint32_t borrow){
    uint32_t v=a-b-borrow;m->c=(uint64_t)a>=(uint64_t)b+borrow;m->v=((a^b)&(a^v))>>31;return nz(m,v);
}
enum {LSL,LSR,ASR,ROR};
static inline uint32_t shift(Machine *m,uint32_t a,uint32_t s,int kind){
    if(!s)return nz(m,a);
    uint32_t v;
    switch(kind){
    case LSL:m->c=s<=32?(a>>(32-s))&1u:0;v=s<32?a<<s:0;break;
    case LSR:m->c=s<=32?(a>>(s-1))&1u:0;v=s<32?a>>s:0;break;
    case ASR:m->c=s<32?(a>>(s-1))&1u:a>>31;v=(uint32_t)((int32_t)a>>(s<32?s:31));break;
    default:s&=31u;v=s?(a>>s)|(a<<(32-s)):a;m->c=v>>31;break;
    }
    return nz(m,v);
}
void runtime_dispatch(Machine *m);
#endif
