#include "walk.h"
#include <string.h>

_Static_assert(sizeof(BS2WalkPlay) == 64, "walk resource layout");

int bs2_find_walk(const uint8_t *data, size_t size, int batter, int lead, BS2WalkPlay *play) {
    const size_t map_begin = 4 + 6*sizeof(*play);
    if (!data || !play || size < map_begin || memcmp(data, "WLK1", 4) ||
        batter < 0 || batter > 1 || lead < 0 || lead > 2) return -1;
    BS2WalkPlay record;
    memcpy(&record, data+4+(3*batter+lead)*sizeof(record), sizeof(record));
    if (record.batter != batter || record.lead != lead || !record.end_tick ||
        record.map_offset < map_begin || record.map_offset >= size ||
        record.routes[0].speed <= 0 || (lead && record.routes[1].speed <= 0)) return -1;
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
        ab->play[0xb] != 3 || ab->play[5] != 4 || ab->defense_action != 2 || !play->end_tick) return -1;
    uint8_t batter_slot = ab->batting_slot+1;
    if (!walk->tick) {
        if (ab->second_base_slot || ab->first_base_slot > 9 || ab->first_base_slot == batter_slot ||
            !!ab->first_base_slot != !!play->lead) return -1;
        walk->lead_slot = ab->first_base_slot;
        walk->positions[0] = play->routes[0].start;
        walk->positions[1] = play->routes[1].start;
    }
    while (walk->tick < until && walk->tick < play->end_tick) {
        ++walk->tick;
        if (walk->lead_slot && stride(&walk->positions[1], &play->routes[1])) {
            if (ab->first_base_slot == walk->lead_slot) ab->first_base_slot = 0;
            ab->second_base_slot = walk->lead_slot;
        }
        if (stride(&walk->positions[0], &play->routes[0]) && !ab->first_base_slot)
            ab->first_base_slot = batter_slot;
    }
    if (walk->tick < play->end_tick) return 0;
    if (ab->first_base_slot != batter_slot || ab->second_base_slot != walk->lead_slot) return -1;
    return 14; /* NextStateAtDefenseEnd for an ordinary walk with no run scored. */
}
