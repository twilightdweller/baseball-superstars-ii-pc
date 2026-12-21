#ifndef BS2_POINTS_H
#define BS2_POINTS_H
#include <stddef.h>
#include <stdint.h>

/* The host replaces GPointShopComponent, a Java overlay outside the game's
   RGB565 upload. The build generates both the panel and its hit targets. */
typedef struct { unsigned x,y,w,h,amount; } PointButton;
#include "points_menu.inc"

enum {
    POINT_H=sizeof point_pixels/sizeof point_pixels[0],
    POINT_W=sizeof point_pixels[0]/sizeof point_pixels[0][0],
    POINT_LEFT=(480-POINT_W)/2, POINT_TOP=(320-POINT_H)/2
};

static int points_open(unsigned ui){
    return ui==32 || ui==33 || ui==34 || ui==35;
}
static const PointButton *points_hit(unsigned x,unsigned y){
    for(unsigned i=0;i<sizeof point_buttons/sizeof point_buttons[0];i++){
        const PointButton *b=&point_buttons[i];
        if(x-POINT_LEFT-b->x<b->w && y-POINT_TOP-b->y<b->h)return b;
    }
    return NULL;
}
static void points_draw(uint16_t *pixels,const PointButton *pressed,unsigned ui){
    /* The shop controller already dims the field. The balance shortcut
       leaves that to Android. Keep the balance itself at full brightness. */
    if(ui<34){
        for(unsigned i=18*480;i<480*320;i++)
            pixels[i]=(uint16_t)((pixels[i]&0xf7deu)>>1);
    }
    for(unsigned y=0;y<POINT_H;y++){
        uint16_t *row=pixels+(y+POINT_TOP)*480+POINT_LEFT;
        for(unsigned x=0;x<POINT_W;x++){
            uint16_t color=point_pixels[y][x];
            if(!color)continue;
            if(pressed && x-pressed->x<pressed->w && y-pressed->y<pressed->h)
                color=(uint16_t)((color&0xf7deu)>>1);
            row[x]=color;
        }
    }
}
#endif
