#include "field_raster.h"
#include <string.h>
#include <stdlib.h>

typedef struct {
    uint16_t sheet,frame;
    int16_t dx,dy;
    uint16_t x,y,w,h,effect,parameter;
} Region;
_Static_assert(sizeof(Region)==20,"Field atlas record width");

int bs2_field_art_open(BS2FieldArt *art,const void *data,size_t size){
    const uint8_t *p=data;
    uint32_t n[3];
    if(!art || !p || size<4112 || memcmp(p,"ART3",4))return -1;
    memcpy(n,p+4,sizeof n);
    if(!n[0] || !n[1] || n[2]>(size-4112)/sizeof(Region))return -1;
    size_t pos=4112+(size_t)n[2]*sizeof(Region);
    if((uint64_t)n[0]*n[1]!=(size-pos)/4 || (size-pos)%4)return -1;
    for(unsigned i=0;i<n[2];++i){
        Region r;
        memcpy(&r,p+4112+i*sizeof r,sizeof r);
        if((unsigned)r.x+r.w>n[0] || (unsigned)r.y+r.h>n[1])return -1;
    }
    *art=(BS2FieldArt){p+4112,p+16,(const uint32_t *)(p+pos),n[0],n[2]};
    return 0;
}
static uint32_t rgb(unsigned red,unsigned green,unsigned blue){
    return 0xff000000u | ((red*255/31)<<16) | ((green*255/63)<<8) | (blue*255/31);
}
static uint32_t composite(const uint8_t *table,unsigned op,unsigned value,uint32_t src,uint32_t dst){
    unsigned r=(src>>19)&31,g=(src>>10)&63,b=(src>>3)&31;
    unsigned dr=(dst>>19)&31,dg=(dst>>10)&63,db=(dst>>3)&31;
    if(op==1 && value<16){
        const uint8_t *fg=table+256*value,*bg=fg+128;
        return rgb(fg[2*r]+bg[2*dr],fg[2*g+1]+bg[2*dg+1],fg[2*b]+bg[2*db]);
    }
    if(op==11)return rgb(value>>11,(value>>5)&63,value&31);
    if(op==13){
        r+=value>>11;g+=(value>>5)&63;b+=value&31;
    }else if(op==2){
        unsigned scale=value==255?256:value;
        r=dr+(r*scale>>8);g=dg+(g*scale>>8);b=db+(b*scale>>8);
    }else return src;
    return rgb(r>31?31:r,g>63?63:g,b>31?31:b);
}
static void sprite(const BS2FieldArt *art,const BS2FieldSprite *op,uint32_t *screen){
    unsigned lo=0,hi=art->count;
    uint32_t key=((uint32_t)op->sheet<<16)|op->frame;
    while(lo<hi){
        unsigned mid=lo+(hi-lo)/2;
        Region r;
        memcpy(&r,art->index+mid*sizeof r,sizeof r);
        uint32_t other=((uint32_t)r.sheet<<16)|r.frame;
        if(other<key)lo=mid+1;
        else hi=mid;
    }
    for(;lo<art->count;++lo){
        Region r;
        memcpy(&r,art->index+lo*sizeof r,sizeof r);
        if(r.sheet!=op->sheet || r.frame!=op->frame)break;
        unsigned effect=op->op?op->op:r.effect;
        unsigned parameter=op->op?op->parameter:r.parameter;
        int mirror=effect==17;
        int x=op->x+(mirror && op->sheet!=11?-r.dx-(int)r.w:r.dx),y=op->y+r.dy;
        int x0=x<0?-x:0,y0=y<0?-y:0;
        int x1=r.w<480-x?r.w:480-x,y1=r.h<320-y?r.h:320-y;
        for(int row=y0;row<y1;++row){
            const uint32_t *src=art->pixels+((size_t)r.y+row)*art->width+r.x;
            for(int col=x0;col<x1;++col){
                uint32_t pixel=src[mirror?(int)r.w-1-col:col];
                if(!(pixel>>24))continue;
                uint32_t *dst=screen+(y+row)*480+x+col;
                *dst=effect?composite(art->blend,effect,parameter,pixel,*dst):pixel;
            }
        }
    }
}
/* CGsGraphics::LineDDAFixedPoint, 0x7df64. Draw both clipped endpoints. */
static void draw_line(const BS2TrailLine *line,uint32_t *screen){
    int x=line->x,y=line->y;
    if((unsigned)x>=480 || (unsigned)y>=320 || (unsigned)line->end_x>=480 ||
       (unsigned)line->end_y>=320)return;
    int dx=abs(line->end_x-x),dy=abs(line->end_y-y);
    int sx=x<line->end_x?1:-1,sy=y<line->end_y?1:-1;
    int distance=dx>=dy?dx:dy;
    if(!distance)return;
    int step=((dx>=dy?dy:dx)<<16)/distance;
    int fraction=-32767;
    unsigned alpha=line->alpha,back=255-alpha;
    unsigned r=line->color>>11,g=(line->color>>5)&63,b=line->color&31;
    for(int i=0;i<=distance;++i){
        if(fraction>0){
            if(dx>=dy)y+=sy;
            else x+=sx;
            fraction-=65536;
        }
        uint32_t *dst=screen+480*y+x;
        uint32_t old=*dst;
        *dst=alpha?rgb((r*alpha+((old>>19)&31)*back)>>8,
                       (g*alpha+((old>>10)&63)*back)>>8,
                       (b*alpha+((old>>3)&31)*back)>>8):rgb(r,g,b);
        if(dx>=dy)x+=sx;
        else y+=sy;
        fraction+=step;
    }
}
void bs2_field_paint(const BS2FieldArt *art,const BS2FieldSprite *ops,unsigned count,
                     const BS2TrailLine *lines,unsigned line_count,uint32_t *screen){
    unsigned order[512],n=0;
    memset(screen,0,480*320*sizeof(*screen));
    if(count>512)return;
    for(unsigned i=0;i<count;++i){
        if(ops[i].depth==INT32_MIN){sprite(art,ops+i,screen);continue;}
        unsigned j=n++;
        while(j && ops[order[j-1]].depth>ops[i].depth){
            order[j]=order[j-1];
            --j;
        }
        order[j]=i;
    }
    for(unsigned i=0;i<line_count;++i)draw_line(lines+i,screen);
    for(unsigned i=0;i<n;++i)sprite(art,ops+order[i],screen);
}
