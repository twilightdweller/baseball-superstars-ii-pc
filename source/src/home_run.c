#include "home_run.h"
#include "batting.h"
#include <string.h>

_Static_assert(sizeof(BS2HomeRun) == 292, "home run resource layout");

/* First leg in the packed resource for each starting base, home first. */
static const unsigned first_leg[] = {0, 4, 7, 9};

int bs2_find_home_run(const uint8_t *data, size_t size, int group, unsigned order,
                      int batter, int occupied, BS2HomeRun *play) {
    /* IsHomerun (0x164264). Only the first shuffled flight has a verified map. */
    if (group < BS2_HOME_RUN || group > BS2_HOME_RUN+2 || order) return 0;
    size_t start = 4+24*sizeof(*play);
    if (!data || !play || size < start || memcmp(data, "HR04", 4) || (unsigned)batter > 1 || (unsigned)occupied > 3) return -1;
    unsigned index = 8*(group-BS2_HOME_RUN)+batter+2*occupied;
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
    for (unsigned runner = 1; runner <= record.occupied; ++runner) {
        for (unsigned base = runner; base < 4; ++base) {
            const BS2WalkRoute *leg = &record.routes[first_leg[runner]+base-runner];
            if (leg->speed <= 0 || memcmp(&leg->bag, &record.routes[base].bag, sizeof(leg->bag)) ||
                (base > runner && memcmp(&leg->start, &leg[-1].bag, sizeof(leg->start)))) return -1;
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
        ab->batting_slot >= 9 || play->occupied > 3 || !play->end_tick) return -1;
    uint8_t *bags[] = {&ab->first_base_slot, &ab->second_base_slot, &ab->third_base_slot};
    if (!state->tick) {
        if (ab->batter_reserved || state->score_tick || state->scored) return -1;
        unsigned seen = 0;
        for (unsigned i = 0; i < 4; ++i) {
            unsigned slot = i ? *bags[i-1] : ab->batting_slot+1;
            if ((i <= play->occupied) != (slot != 0) || slot > 9 || (slot && (seen & (1u << slot)))) return -1;
            if (!slot) continue;
            seen |= 1u << slot;
            state->slots[i] = (uint8_t)slot;
            state->bases[i] = (uint8_t)i;
            state->positions[i] = play->routes[first_leg[i]].start;
        }
    }
    while (state->tick < until && state->tick < play->end_tick) {
        ++state->tick;
        if (state->tick == play->call_tick) ab->play[11] = 6;
        *bags[0] = *bags[1] = *bags[2] = 0;
        /* RunnerMgr reports the leading player first if two players
           temporarily share a base. Credit home on the following tick. */
        for (int i = play->occupied; i >= 0; --i) {
            unsigned base = state->bases[i];
            if (base < (unsigned)i || base > 4) return -1;
            if (base < 4) {
                const BS2WalkRoute *leg = &play->routes[first_leg[i]+base-i];
                if (arrived(&state->positions[i], leg)) base = ++state->bases[i];
            } else if (!(state->scored & (1u << i))) {
                if (!i) {
                    /* DrawDefenseScore counts down once per run plus a final interval. */
                    if (state->scored != (1u << (play->occupied+1))-2 ||
                        state->tick+(2+play->occupied)*play->duration+1 != play->end_tick) return -1;
                    state->score_tick = state->tick;
                }
                state->scored |= 1u << i;
                credit_run(ab);
            }
            if (base && base < 4 && !*bags[base-1]) *bags[base-1] = state->slots[i];
        }
    }
    if (state->tick < play->end_tick) return 0;
    if (!state->score_tick) return -1;
    return bs2_finish_field_play(ab);
}
