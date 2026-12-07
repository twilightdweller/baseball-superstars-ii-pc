#include "fly_out.h"
#include "pitch_rules.h"
#include <string.h>

_Static_assert(sizeof(BS2FlyOut) == 12, "fly-out resource layout");

_Static_assert(sizeof(BS2MapDraw) == 12, "minimap drawing layout");

int bs2_fly_map_frame(const uint8_t *data, size_t size, const BS2FlyOut *fly,
                      unsigned tick, const uint8_t **commands) {
    if (!fly) return -1;
    return bs2_field_map_frame(data, size, fly->map_offset, fly->end_tick, tick, commands);
}

int bs2_field_map_frame(const uint8_t *data, size_t size, size_t offset, unsigned end_tick,
                        unsigned tick, const uint8_t **commands) {
    if (!data || !commands || !tick || !end_tick) return -1;
    if (tick > end_tick) tick = end_tick;
    for (unsigned frame = 1; frame <= tick; ++frame) {
        uint16_t count;
        if (offset > size || size-offset < sizeof(count)) return -1;
        memcpy(&count, data+offset, sizeof(count));
        offset += sizeof(count);
        if (!count || count > (size-offset)/sizeof(BS2MapDraw)) return -1;
        if (frame == tick) {
            *commands = data+offset;
            return count;
        }
        offset += count*sizeof(BS2MapDraw);
    }
    return -1;
}

int bs2_find_fly_out(const uint8_t *data, size_t size, int group, unsigned order,
                     int batter, unsigned outs, BS2FlyOut *result) {
    uint32_t count;
    if (!data || !result || size < sizeof(count)) return -1;
    memcpy(&count, data, sizeof(count));
    if (count > (size-sizeof(count))/sizeof(*result)) return -1;
    size_t end = sizeof(count)+count*sizeof(*result);
    for (size_t offset = sizeof(count); offset < end; offset += sizeof(*result)) {
        BS2FlyOut fly;
        memcpy(&fly, data+offset, sizeof(fly));
        if (fly.group != group || fly.order != order ||
            fly.batter != batter || fly.starting_outs != outs) continue;
        if (fly.fielder >= 9 || !fly.catch_tick || fly.catch_tick > fly.out_tick ||
            fly.out_tick > fly.end_tick || fly.map_offset < end || fly.map_offset >= size || outs >= 3) return -1;
        *result = fly;
        return 1;
    }
    return 0;
}

int bs2_step_fly_out(BS2AtBat *ab, const BS2FlyOut *fly, unsigned tick) {
    if (!ab || !fly || ab->first_base_slot || ab->second_base_slot || ab->third_base_slot || ab->batting_slot >= 9 || fly->starting_outs >= 3) return -1;
    uint8_t *p = ab->play;
    if (!p[0x11] || p[0x1c] || (p[0x1f] && p[0xb] != 13) ||
        p[6] != fly->starting_outs + (p[0x1f] != 0)) return -1;
    if (tick < fly->out_tick) return 0;
    if (!p[0x1f]) {
        p[0x1e] = p[0x1f] = 1; /* CCLDefenseEnv::JudgeFlyOut(false), 0xae1dc. */
        p[0xb] = 13;
        ++p[6]; /* CCLDefenseMain::JudgeProcess, ordinary out. */
    }
    if (tick < fly->end_tick) return 0;
    return bs2_finish_field_play(ab);
}

int bs2_finish_field_play(BS2AtBat *ab) {
    if (!ab || ab->batting_slot >= 9 || ab->play[6] > 3) return -1;
    if (!ab->batter_reserved) {
        ab->batter_reserved = 1; /* EndOfDefense -> RsvNextBatter(0), 0x16cb52. */
        ab->reserved_slot = (ab->batting_slot + 1) % 9;
    }
    return ab->play[6] == 3 ? 25 : 14; /* NextStateAtDefenseEnd for the supported throws and catches. */
}

int bs2_begin_next_batter(BS2AtBat *ab) {
    if (!ab || !ab->batter_reserved || ab->reserved_slot >= 9 || ab->play[6] >= 3)
        return -1;
    bs2_reset_sb(ab->play);
    ab->batting_slot = ab->reserved_slot;
    ab->batter_reserved = ab->defense_action = 0;
    ab->play[0x0b] = ab->play[0x0c] = 0;
    ab->play[0x10] = ab->play[0x11] = ab->play[0x1c] = ab->play[0x1e] = ab->play[0x1f] = 0;
    return 0;
}

_Static_assert(sizeof(BS2OccupiedFly) == 16, "occupied fly layout");

int bs2_find_occupied_fly(const uint8_t *data, size_t size, int group, unsigned order,
                          int batter, unsigned outs, unsigned occupied, int single, BS2OccupiedFly *result) {
    uint32_t count;
    if (!data || !result || size < 4) return -1;
    memcpy(&count, data, 4);
    if (count > (size-4)/sizeof(*result)) return -1;
    size_t end = 4 + count*sizeof(*result);
    for (size_t i = 4; i < end; i += sizeof(*result)) {
        BS2OccupiedFly play;
        memcpy(&play, data+i, sizeof(play));
        const BS2FlyOut *f = &play.field;
        if (f->group != group || f->order != order || f->batter != batter ||
            f->starting_outs != outs || play.occupied != occupied || play.single != single) continue;
        if (!occupied || occupied > 3 || outs >= 3 || f->fielder >= 9 ||
            !f->catch_tick || !f->out_tick || f->catch_tick > f->end_tick || f->out_tick > f->end_tick ||
            f->map_offset < end || f->map_offset >= size || play.changes > (f->map_offset-end)/4 ||
            (play.score_tick && (outs == 2 || occupied != 3 || play.score_tick <= f->catch_tick ||
                                 play.score_tick > f->end_tick))) return -1;
        *result = play;
        return 1;
    }
    return 0;
}

/* RunnerMgr occupancy changes precede the minimap. Keep actual lineup slots
   across object compaction at defense end, including after a sacrifice fly. */
int bs2_step_occupied_fly(BS2AtBat *ab, BS2FlyState *state, const BS2OccupiedFly *play,
                          const uint8_t *data, size_t size, unsigned tick) {
    if (!ab || !state || !play || !data || !ab->play[0x11] || ab->play[0x1c] ||
        ab->batting_slot >= 9 || !play->occupied || play->occupied > 3) return -1;
    const BS2FlyOut *f = &play->field;
    if (f->map_offset >= size || f->map_offset < 4u*play->changes || !f->end_tick) return -1;
    const uint8_t *events = data+f->map_offset-4u*play->changes;
    uint8_t *bags[] = {&ab->first_base_slot, &ab->second_base_slot, &ab->third_base_slot};
    if (!state->tick) {
        if (ab->batter_reserved || ab->play[6] != f->starting_outs || ab->play[6] >= 3) return -1;
        state->slots[1] = ab->batting_slot+1;
        for (unsigned i=0; i<3; ++i) {
            unsigned expected = i < play->occupied ? (ab->batting_slot+8u-i)%9+1 : 0;
            if (*bags[i] != expected) return -1;
            state->slots[i+2] = *bags[i];
        }
    }
    while (state->tick < tick && state->tick < f->end_tick) {
        unsigned now = ++state->tick;
        if (state->next_change < play->changes) {
            const uint8_t *event = events+4*state->next_change;
            if (event[0] < now) return -1;
            if (event[0] == now) {
                unsigned seen = 0;
                for (unsigned i=1; i<=3; ++i) {
                    unsigned id = event[i];
                    if (id > 1u+play->occupied || (id && (seen & (1u<<id)))) return -1;
                    seen |= 1u<<id;
                }
                for (unsigned i=0; i<3; ++i) *bags[i] = state->slots[event[i+1]];
                ++state->next_change;
            }
        }
        /* With an infield fly the out can precede possession. */
        if (now == f->catch_tick) ab->play[0x1e] = 1;
        if (now == f->out_tick) {
            ab->play[0x1f] = 1;
            ab->play[11] = 13;
            ++ab->play[6];
        }
        if (now == play->score_tick) {
            if (ab->play[6] >= 3 || ab->third_base_slot) return -1;
            ++ab->play[0x130];
            ++ab->play[0x142];
        }
    }
    if (state->tick < f->end_tick) return 0;
    if (state->next_change != play->changes) return -1;
    return bs2_finish_field_play(ab);
}
