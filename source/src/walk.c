#include "walk.h"
#include <string.h>

_Static_assert(sizeof(BS2WalkPlay) == 120, "walk resource layout");

/* Bit zero identifies the batter, followed by the runners on first, second and third. */
int bs2_find_walk(const uint8_t *data, size_t size, unsigned count, unsigned players, BS2WalkPlay *play) {
    if (!data || !play || size < 4 || count < 1 || count > 4 || players >= (1u << count)) return -1;
    BS2WalkPlay record = {0};
    size_t map_begin;
    if (!memcmp(data, "WLK2", 4)) {
        map_begin = 4 + 30*sizeof(record);
        if (size < map_begin) return -1;
        unsigned index = (1u << count) - 2 + players;
        memcpy(&record, data+4+index*sizeof(record), sizeof(record));
        if (record.count != count || record.players != players) return -1;
    } else if (!memcmp(data, "WLK1", 4)) {
        /* Checkpoint 20 stored two routes and indexed the runner separately. */
        map_begin = 4 + 6*64;
        if (count > 2 || size < map_begin) return -1;
        unsigned batter = players & 1, lead = count == 1 ? 0 : 1+(players >> 1);
        memcpy(&record, data+4+(3*batter+lead)*64, 64);
        if (record.count != batter || record.players != lead) return -1;
        record.count = (uint8_t)count;
        record.players = (uint8_t)players;
    } else return -1;
    if (!record.end_tick || record.map_offset < map_begin || record.map_offset >= size) return -1;
    for (unsigned i = 0; i < count; ++i)
        if (record.routes[i].speed <= 0) return -1;
    *play = record;
    return 0;
}

static int stride(BS2Point3 *position, const BS2WalkRoute *route) {
    bs2_move_runner_to_base(position, &route->bag, route->speed);
    return position->x == route->bag.x && position->y == route->bag.y && position->z == route->bag.z;
}

int bs2_step_walk(BS2AtBat *ab, BS2Walk *walk, const BS2WalkPlay *play, unsigned until) {
    if (!ab || !walk || !play || !ab->batter_reserved || ab->batting_slot >= 9 ||
        ab->reserved_slot != (ab->batting_slot+1)%9 || ab->play[6] >= 3 ||
        ab->play[0xb] != 3 || ab->play[5] != 4 || ab->defense_action != 2 ||
        !play->end_tick || !play->count || play->count > 4) return -1;
    uint8_t *bags[] = {&ab->first_base_slot, &ab->second_base_slot, &ab->third_base_slot};
    if (!walk->tick) {
        unsigned seen = 0;
        for (unsigned i = 0; i < 4; ++i) {
            unsigned slot = i ? *bags[i-1] : ab->batting_slot+1;
            if ((i < play->count) != (slot != 0) || slot > 9 || (slot && (seen & (1u << slot)))) return -1;
            seen |= 1u << slot;
            walk->slots[i] = (uint8_t)slot;
            walk->positions[i] = play->routes[i].start;
        }
    }
    while (walk->tick < until && walk->tick < play->end_tick) {
        ++walk->tick;
        /* Score on the next update. With two outs the forced runners must
           all be safe, including the batter at first. */
        int home = (walk->arrived & (1u << 3)) != 0;
        int forces_safe = ab->play[6] < 2 || walk->arrived == 0x0f;
        if (home && forces_safe && !walk->scored) {
            ++ab->play[0x130]; /* First inning, visiting team in batting practice. */
            ++ab->play[0x142];
            walk->scored = 1;
        }
        for (unsigned i = 0; i < play->count; ++i) {
            if (stride(&walk->positions[i], &play->routes[i])) walk->arrived |= 1u << i;
        }
        /* RunnerMgr scans the leading runner first when two runners overlap. */
        for (unsigned i = 0; i < 3; ++i) {
            if (!(walk->arrived & (2u << i))) *bags[i] = walk->slots[i+1];
            else *bags[i] = 0;
            if (!*bags[i] && (walk->arrived & (1u << i))) *bags[i] = walk->slots[i];
        }
    }
    if (walk->tick < play->end_tick) return 0;
    if (play->count == 4 && !walk->scored) return -1;
    for (unsigned i = 0; i < 3; ++i)
        if (*bags[i] != walk->slots[i]) return -1;
    return 14;
}
