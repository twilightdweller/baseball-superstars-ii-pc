#include "game.h"
#include "batting.h"
#include "fly_out.h"
#include "pitch_rules.h"
#include "simulation.h"
#include <string.h>

enum { PATTERNS = 8, INNING = 0x12f, HOME = 0x143 };

static uint32_t word(const uint8_t *p) {
    uint32_t n;
    memcpy(&n, p, sizeof n);
    return n;
}

int bs2_game_start(BS2Game *g, BS2AtBat *ab, const uint8_t *data, size_t size, uint32_t seed) {
    if (!g || !ab || !data || size != PATTERNS+72*9 || memcmp(data, "MAT1", 4) ||
        !(word(data+4) & 65535) || !(word(data+4) >> 16)) return -1;
    *g = (BS2Game){.data=data, .size=size, .cpu_seed=seed};
    *ab = (BS2AtBat){0};
    ab->play[0x12d]=9;
    ab->play[INNING]=1;
    ab->play[10]=1;
    return 0;
}

/* CPitchPattern::setBallCount/searchPattern/getPitchResult, 0xbfa84..0xbfbb4.
   The final column distinguishes empty bases from runners with 0/1 or 2 outs. */
int bs2_game_target(const BS2Game *g, const BS2AtBat *ab, uint32_t *seed, BS2Point2 *target) {
    if (!g || !g->data || !ab || !seed || !target || ab->play[6]>2 ||
        ab->play[5]>3 || ab->play[4]>2) return -1;
    int runners = !!ab->first_base_slot + !!ab->second_base_slot + !!ab->third_base_slot;
    int type = runners==0 ? 3 : ab->play[6]==2 ? 2 : 1;
    const uint8_t *row = g->data+PATTERNS;
    for (int i=0; i<72; ++i) {
        const uint8_t *r = g->data+PATTERNS+9*i;
        if (r[8]==type && !memcmp(r, ab->play+4, 3)) { row=r; break; }
    }
    unsigned roll=bs2_random_below(seed,10000), threshold=0;
    int kind=0;
    while (kind<4) {
        threshold+=100u*row[3+kind];
        if (roll<threshold) break;
        ++kind;
    }
    /* SetAIPitchPos, 0x172c6c. Figure half widths 7,7 and limits 22-6,14. */
    if (kind==4) {
        if (runners && runners!=3) return 4;
        kind=1; /* 0x172e7e: with empty or loaded bases, throw strike B. */
    }
    int x,y;
    if (!kind) {
        int radius=(int)bs2_random_below(seed,2);
        unsigned span=radius ? 2u : 1u; /* Equal endpoints still advance the RNG. */
        x=(int)bs2_random_below(seed,span)-radius;
        y=(int)bs2_random_below(seed,span)-radius;
    } else if (kind==3) {
        x=8+(int)bs2_random_below(seed,8);
        y=7+(int)bs2_random_below(seed,7);
        if (ab->batting_slot%2) x=-x;
        if (!bs2_random_below(seed,3)) x=-x;
        if (bs2_random_below(seed,2)) y=-y;
    } else {
        x=kind==2 ? 3+(int)bs2_random_below(seed,6) : 2+(int)bs2_random_below(seed,2);
        y=kind==2 ? 3+(int)bs2_random_below(seed,5) : 2+(int)bs2_random_below(seed,2);
        if (bs2_random_below(seed,2)) x=-x;
        if (bs2_random_below(seed,2)) y=-y;
    }
    *target=(BS2Point2){x,y};
    return kind;
}

/* CBBGPlayData::UpdateInning, 0xd8230. */
int bs2_game_switch(uint8_t *p) {
    if (p[6]<3) return 0;
    if (p[9]) {
        ++p[INNING];
        unsigned cell=0x130+2*(p[INNING]%9);
        p[cell]=p[cell+1]=0;
    }
    uint8_t side=p[9];
    p[9]=p[10]; p[10]=side;
    bs2_reset_sbo(p);
    return 1;
}

/* CSimulation::MoveRunner (0xebe74), Hit, Homerun and the walk path in
   Init_Judge. On hits simulation advances all runners, including across a gap. */
static void move(BS2AtBat *ab, unsigned distance, int include_batter) {
    uint8_t old[4] = {include_batter ? (uint8_t)(ab->batting_slot+1) : 0,
                      ab->first_base_slot, ab->second_base_slot, ab->third_base_slot};
    uint8_t next[4]={0};
    for (unsigned i=0; i<4; ++i) {
        if (!old[i]) continue;
        if (i+distance>3) {
            bs2_game_score(ab->play);
            ab->play[0x163]=1;
        } else next[i+distance]=old[i];
    }
    ab->first_base_slot=next[1];
    ab->second_base_slot=next[2];
    ab->third_base_slot=next[3];
}

/* Enter the CSimulation::Batting dispatch with the undirected pattern from
   the live swing. Auto-play and human batting have different pre-contact RNG. */
int bs2_game_contact(BS2Game *g, BS2AtBat *ab, int pattern, uint32_t *seed) {
    if (!g || !g->data || !ab || !seed || (unsigned)pattern>=24 || ab->batter_reserved ||
        ab->batting_slot>=9 || ab->play[6]>=3 || ab->play[9]) return -1;
    uint8_t *p=ab->play;
    int result=GAME_GROUND;
    unsigned speed=(word(g->data+4) >> (16*(ab->batting_slot%2))) & 65535;
    unsigned distance=0;
    switch (pattern-pattern%3) {
    case BS2_FOUL:
        bs2_increment_strike_to_two(p);
        p[0x1c]=1;
        return GAME_FOUL;
    case BS2_FLY_OUT:
        ++p[6];
        /* SacrificeHit(false), 0xec28e. The original flags and removes the
           runner. This path does not call IncInnScore. */
        if (bs2_random_below(seed,10000)<1000 && ab->third_base_slot && p[6]!=3) {
            ab->third_base_slot=0;
            p[0x1c]=0; p[0x1f]=p[0x163]=1;
        }
        result=GAME_FLY;
        break;
    case BS2_GROUND_OUT: {
        unsigned chance=bs2_random_below(seed,10000);
        if (chance<bs2_random_below(seed,speed)) { distance=1; break; }
        result=GAME_GROUND;
        if (p[6]<2 && bs2_random_below(seed,10000)<6000 &&
            (ab->first_base_slot || ab->second_base_slot) && !ab->third_base_slot) {
            move(ab,1,0);
            p[0x13]=1;
            result=GAME_SACRIFICE;
        }
        ++p[6];
        break;
    }
    case BS2_SINGLE:
    case BS2_DOUBLE: {
        unsigned chance=bs2_random_below(seed,666);
        distance=pattern<BS2_DOUBLE ? 1u : 2u;
        if (chance<bs2_random_below(seed,speed)) ++distance;
        break;
    }
    case BS2_HOME_RUN: distance=4; break;
    default: return -1;
    }
    if (distance) {
        move(ab,distance,1);
        ++g->hits;
        if (distance==4) ++g->homers;
        result=GAME_SINGLE+(int)distance-1;
    }
    ++g->appearances;
    bs2_finish_field_play(ab);
    return result;
}

int bs2_game_judged(BS2Game *g, BS2AtBat *ab) {
    if (!g || !ab || !ab->batter_reserved || ab->play[9]) return -1;
    if (ab->play[0xb]==3) {
        /* Ordinary ball four. Only consecutive occupied bases from first
           are forced. Defense holds runners beyond the first empty bag. */
        uint8_t incoming=(uint8_t)(ab->batting_slot+1);
        uint8_t *bags[]={&ab->first_base_slot, &ab->second_base_slot, &ab->third_base_slot};
        for (unsigned i=0; incoming && i<3; ++i) {
            uint8_t previous=*bags[i];
            *bags[i]=incoming;
            incoming=previous;
        }
        if (incoming) bs2_game_score(ab->play);
        ++g->walks;
        ++g->appearances;
        return GAME_WALK;
    }
    if (ab->play[0xb]!=5) return -1;
    ++g->strikeouts;
    ++g->appearances;
    return GAME_STRIKEOUT;
}

/* Simulate in independent translated memory. Publish a turn only after a
   third out or a winning play. Never consume a seed on a failed turn. */
static int home_turn(BS2Game *g, BS2AtBat *ab, BS2LiveField *cpu) {
    uint8_t *p=ab->play;
    unsigned start=p[HOME];
    if (!bs2_game_switch(p) || bs2_cpu_begin(cpu,g->home_slot,p,g->cpu_seed)) return -1;
    for (unsigned pitch=1; pitch<=512; ++pitch) {
        BS2CpuPitch next;
        int done=bs2_cpu_pitch(cpu,&next);
        if (done<0) return -1;
        g->cpu_seed=next.seed;
        g->home_slot=next.slot;
        g->home_pitches=pitch;
        g->home_runs=next.play[HOME]-start;
        p[6]=next.play[6];
        memcpy(p+0x130,next.play+0x130,0x144-0x130);
        memcpy(p+0x158,next.play+0x158,2);
        if (bs2_play_game_over(p)) return 2;
        if (done) {
            if (!bs2_game_switch(p) || bs2_begin_next_batter(ab)) return -1;
            return 1;
        }
    }
    return -1;
}

int bs2_game_next(BS2Game *g, BS2AtBat *ab, const void *image, size_t size) {
    if (!g || !g->data || !ab || !ab->batter_reserved || ab->play[9] ||
        ab->reserved_slot>=9 || g->home_slot>=9 || ab->play[6]>3) return -1;
    if (ab->play[6]<3) return bs2_begin_next_batter(ab);
    BS2Game turn=*g;
    BS2AtBat batter=*ab;
    batter.first_base_slot=batter.second_base_slot=batter.third_base_slot=0;
    turn.home_pitches=turn.home_runs=0;
    int result=2;
    if (!bs2_play_game_over(batter.play)) {
        BS2LiveField *cpu=bs2_field_open(image,size);
        if (!cpu) return -1;
        result=home_turn(&turn,&batter,cpu);
        bs2_field_close(cpu);
        if (result<0) return -1;
    }
    *g=turn;
    *ab=batter;
    return result;
}
