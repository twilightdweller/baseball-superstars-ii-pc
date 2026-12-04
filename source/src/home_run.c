#include "home_run.h"
#include "batting.h"
#include <string.h>

_Static_assert(sizeof(BS2HomeRun) == 208, "home run resource layout");

int bs2_find_home_run(const uint8_t *data, size_t size, int group, unsigned order,
                      int batter, int occupied, BS2HomeRun *play) {
    /* IsHomerun (0x164264). Only the first shuffled flight has a verified map. */
    if (group < BS2_HOME_RUN || group > BS2_HOME_RUN+2 || order) return 0;
    if (occupied && batter != 0) return 0;
    size_t start = 4+9*sizeof(*play);
    if (!data || !play || size < start || memcmp(data, "HR02", 4) || (unsigned)batter > 1 || (unsigned)occupied > 1) return -1;
    unsigned index = 3*(group-BS2_HOME_RUN)+batter+2*occupied;
    BS2HomeRun record;
    memcpy(&record, data+4+index*sizeof(record), sizeof(record));
    if (record.group != group || record.batter != batter || record.occupied != occupied || !record.call_tick || !record.duration ||
        record.call_tick+(2+occupied)*record.duration+1 >= record.end_tick ||
        record.map_offset < start || record.map_offset >= size) return -1;
    for (unsigned i = 0; i < 4; ++i) {
        const BS2WalkRoute *leg = &record.routes[i];
        if (leg->speed <= 0 || !memcmp(&leg->start, &leg->bag, sizeof(leg->bag)) ||
            memcmp(&leg->bag, &record.routes[(i+1)%4].start, sizeof(leg->bag))) return -1;
    }
    if (occupied) {
        for (unsigned i = 4; i < 7; ++i) {
            const BS2WalkRoute *leg = &record.routes[i];
            if (leg->speed <= 0 || memcmp(&leg->bag, &record.routes[i-3].bag, sizeof(leg->bag)) ||
                (i > 4 && memcmp(&leg->start, &record.routes[i-1].bag, sizeof(leg->start)))) return -1;
        }
    }
    *play = record;
    return 1;
}

static int arrived(BS2Point3 *position, const BS2WalkRoute *leg) {
    bs2_move_runner_to_base(position, &leg->bag, leg->speed);
    return !memcmp(position, &leg->bag, sizeof(leg->bag));
}

static void credit_run(BS2AtBat *ab) {
    ++ab->play[0x130];
    ++ab->play[0x142];
}

int bs2_step_home_run(BS2AtBat *ab, BS2HomeRunState *state, const BS2HomeRun *play, unsigned until) {
    if (!ab || !state || !play || !ab->play[0x11] || ab->play[0x1c] || ab->play[6] >= 3 ||
        ab->batting_slot >= 9 || state->bases > 4 || state->lead_base > 4 || !play->end_tick) return -1;
    if (!state->tick) {
        if (!!ab->first_base_slot != play->occupied || ab->second_base_slot || ab->third_base_slot ||
            ab->batter_reserved || state->bases || state->score_tick || state->lead_scored ||
            ab->first_base_slot > 9 || ab->first_base_slot == ab->batting_slot+1) return -1;
        state->position = play->routes[0].start;
        state->lead_slot = ab->first_base_slot;
        state->lead_base = play->occupied;
        if (play->occupied) state->lead_position = play->routes[4].start;
    }
    while (state->tick < until && state->tick < play->end_tick) {
        ++state->tick;
        if (state->tick == play->call_tick) ab->play[11] = 6;
        /* The lead runner starts off first. Each player scores one update
           after reaching home. Only the batter starts the score display. */
        if (play->occupied) {
            if (!state->lead_base) return -1;
            if (state->lead_base < 4) {
                if (arrived(&state->lead_position, &play->routes[3+state->lead_base]))
                    ++state->lead_base;
            } else if (!state->lead_scored) {
                credit_run(ab);
                state->lead_scored = 1;
            }
        }
        if (state->bases < 4) {
            if (arrived(&state->position, &play->routes[state->bases])) ++state->bases;
        } else if (!state->score_tick) {
            /* DrawDefenseScore (0x16bc54) counts down once per run and
               once more before defense releases the next batter. */
            if (state->lead_scored != play->occupied ||
                state->tick+(2+play->occupied)*play->duration+1 != play->end_tick) return -1;
            state->score_tick = state->tick;
            credit_run(ab);
        }
        uint8_t *bags[] = {&ab->first_base_slot, &ab->second_base_slot, &ab->third_base_slot};
        for (unsigned i = 1; i <= 3; ++i) {
            *bags[i-1] = state->lead_base == i ? (uint8_t)state->lead_slot :
                         state->bases == i ? ab->batting_slot+1 : 0;
        }
    }
    if (state->tick < play->end_tick) return 0;
    if (!state->score_tick) return -1;
    return bs2_finish_field_play(ab);
}
