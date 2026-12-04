#include "home_run.h"
#include "batting.h"
#include <string.h>

_Static_assert(sizeof(BS2HomeRun) == 124, "home run resource layout");

int bs2_find_home_run(const uint8_t *data, size_t size, int group, unsigned order,
                      int batter, BS2HomeRun *play) {
    /* IsHomerun (0x164264). Only the first shuffled flight has a verified map. */
    if (group < BS2_HOME_RUN || group > BS2_HOME_RUN+2 || order) return 0;
    size_t start = 4+6*sizeof(*play);
    if (!data || !play || size < start || memcmp(data, "HR01", 4) || (unsigned)batter > 1) return -1;
    unsigned index = 2*(group-BS2_HOME_RUN)+batter;
    BS2HomeRun record;
    memcpy(&record, data+4+index*sizeof(record), sizeof(record));
    if (record.group != group || record.batter != batter || !record.call_tick || !record.duration ||
        record.call_tick+2*record.duration+1 >= record.end_tick ||
        record.map_offset < start || record.map_offset >= size) return -1;
    for (unsigned i = 0; i < 4; ++i) {
        const BS2WalkRoute *leg = &record.routes[i];
        if (leg->speed <= 0 || !memcmp(&leg->start, &leg->bag, sizeof(leg->bag)) ||
            memcmp(&leg->bag, &record.routes[(i+1)%4].start, sizeof(leg->bag))) return -1;
    }
    *play = record;
    return 1;
}

int bs2_step_home_run(BS2AtBat *ab, BS2HomeRunState *state, const BS2HomeRun *play, unsigned until) {
    if (!ab || !state || !play || !ab->play[0x11] || ab->play[0x1c] || ab->play[6] >= 3 ||
        ab->batting_slot >= 9 || state->bases > 4 || !play->end_tick) return -1;
    if (!state->tick) {
        if (ab->first_base_slot || ab->second_base_slot || ab->third_base_slot || ab->batter_reserved ||
            state->bases || state->score_tick) return -1;
        state->position = play->routes[0].start;
    }
    while (state->tick < until && state->tick < play->end_tick) {
        ++state->tick;
        if (state->tick == play->call_tick) ab->play[11] = 6;
        if (state->bases < 4) {
            const BS2WalkRoute *leg = &play->routes[state->bases];
            bs2_move_runner_to_base(&state->position, &leg->bag, leg->speed);
            if (!memcmp(&state->position, &leg->bag, sizeof(leg->bag))) {
                ++state->bases;
                uint8_t slot = ab->batting_slot+1;
                ab->first_base_slot = state->bases == 1 ? slot : 0;
                ab->second_base_slot = state->bases == 2 ? slot : 0;
                ab->third_base_slot = state->bases == 3 ? slot : 0;
            }
        } else if (!state->score_tick) {
            /* Defense credits home on the following update. DrawDefenseScore
               (0x16bc54) then runs two countdowns before defense exits. */
            if (state->tick+2*play->duration+1 != play->end_tick) return -1;
            state->score_tick = state->tick;
            ++ab->play[0x130];
            ++ab->play[0x142];
        }
    }
    if (state->tick < play->end_tick) return 0;
    if (!state->score_tick) return -1;
    return bs2_finish_field_play(ab);
}
