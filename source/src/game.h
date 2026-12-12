#ifndef BS2_GAME_H
#define BS2_GAME_H
#include "taken_pitch.h"

/* A fixed matchup using the APK's simulation rules after human contact.
   Keep presentation and extracted CPU data out of the original play layout. */
typedef struct {
    const uint8_t *data;
    size_t size;
    uint32_t cpu_seed;
    unsigned home_slot, home_runs, hits, homers, walks, strikeouts, appearances;
} BS2Game;

enum BS2Result {
    GAME_FOUL, GAME_FLY, GAME_GROUND, GAME_SACRIFICE, GAME_SINGLE, GAME_DOUBLE,
    GAME_TRIPLE, GAME_HOMER, GAME_WALK, GAME_STRIKEOUT, GAME_FORCE, GAME_DOUBLE_PLAY, GAME_SAC_FLY
};
int bs2_game_start(BS2Game *game, BS2AtBat *ab, const uint8_t *data, size_t size, uint32_t seed);
/* Target is relative to plate center in virtual pixels. 4 requests a pickoff. */
int bs2_game_target(const BS2Game *game, const BS2AtBat *ab, uint32_t *seed, BS2Point2 *target);
int bs2_game_contact(BS2Game *game, BS2AtBat *ab, int pattern, uint32_t *seed);
int bs2_game_judged(BS2Game *game, BS2AtBat *ab);
int bs2_game_switch(uint8_t *play);
/* Advance past a finished appearance, including the CPU half if necessary.
   0 = next batter, 1 = inning break, 2 = final, negative = invalid state. */
int bs2_game_next(BS2Game *game, BS2AtBat *ab);
#endif
