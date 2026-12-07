#include "trajectory.h"
#include <string.h>

/* CCLParabolaMovement::CalcTrajectory (0xb6d40). Positions and velocities
   use signed Q18. Vertical integration uses three times the display height. */
enum { GRAVITY = 2569011, AIR = 2621, ROLL = 78643, BOUNCE = 78643,
       MIN_BOUNCE = 786432, HALF = 131072, HORIZONTAL_SCALE = 432537 };
enum { HALF_CONTACT = 1, FULL_CONTACT, RANDOM_REBOUND };

typedef struct {
    BS2Point3 start, velocity;
    uint32_t foul, responses;
} Launch;

typedef struct {
    uint32_t index, kind;
    BS2Point3 point, velocity;
} Response;

_Static_assert(sizeof(Launch) == 32 && sizeof(Response) == 32, "batting launch layout");

static int32_t add(int32_t a, int32_t b) {
    return (int32_t)((uint32_t)a+(uint32_t)b);
}

static int32_t sub(int32_t a, int32_t b) {
    return (int32_t)((uint32_t)a-(uint32_t)b);
}

static int32_t mul(int32_t a, int32_t b) {
    return (int32_t)(((int64_t)a*b+HALF)>>18);
}

static uint32_t magnitude(int32_t v) {
    return v < 0 ? 0u-(uint32_t)v : (uint32_t)v;
}

static uint32_t square(int32_t v) {
    int64_t part = v >> 9;
    return (uint32_t)((part*part)>>18);
}

/* CLMath::xLength3 (0xbb2f4), expressed in whole stadium units. Each
   component loses its fractional bits separately before the square root. */
static int32_t length(BS2Point3 v) {
    uint32_t n = square(v.x)+square(v.y)+square(v.z);
    uint32_t root = 0;
    for (uint32_t bit = 1u<<30; bit; bit >>= 2) {
        if (n >= root+bit) {
            n -= root+bit;
            root = (root>>1)+bit;
        } else root >>= 1;
    }
    return (int32_t)root;
}

/* The first ground crossing walks a normalized vector from the previous
   displayed point (0xb7458). Count those steps without an unbounded loop. */
static int ground_crossing(BS2Point3 *p, BS2Point3 previous) {
    BS2Point3 delta = {sub(p->x,previous.x), sub(p->y,previous.y), sub(p->z,previous.z)};
    int32_t scale = length(delta);
    if (!scale || delta.y/scale <= 0) return -1;
    int32_t dy = delta.y/scale;
    int64_t steps = (-(int64_t)previous.y+dy-1)/dy;
    if (steps < 1) steps = 1;
    p->x = add(previous.x, (int32_t)(steps*(delta.x/scale)));
    p->z = add(previous.z, (int32_t)(steps*(delta.z/scale)));
    return 0;
}

static int32_t middle(int32_t a, int32_t b) {
    return add(a, (int32_t)(((int64_t)sub(b,a)+1)>>1));
}

static int solve(const Launch *launch, const uint8_t *events, BS2Point3 *path) {
    BS2Point3 p = launch->start, v = launch->velocity;
    unsigned n = 1, used = 0, bounces = 0, tail = 0;
    int rolling = 0;
    path[0] = p;
    p.y = add(p.y,add(p.y,p.y));
    while (n < BS2_TRAJECTORY_LIMIT) {
        if (rolling && !length(v)) break;
        int drag = rolling ? ROLL : AIR;
        BS2Point3 next = {sub(v.x,mul(v.x,drag)), v.y, sub(v.z,mul(v.z,drag))};
        int32_t ay = rolling ? 0 : sub(GRAVITY,mul(v.y,AIR));
        next.y = add(v.y,ay);
        p.x = add(p.x,next.x);
        p.y = add(p.y,next.y);
        p.z = add(p.z,next.z);
        rolling = p.y >= -HALF;
        if (rolling) {
            ++bounces;
            if (magnitude(next.y) >= MIN_BOUNCE && magnitude(next.y) > magnitude(ay ? ay : GRAVITY)) {
                if (bounces == 1 && p.y && ground_crossing(&p,path[n-1])) return -1;
                int32_t damping = mul(BOUNCE,HORIZONTAL_SCALE);
                next.x = mul(v.x,damping);
                next.y = sub(0,mul(v.y,BOUNCE));
                next.z = mul(v.z,damping);
            } else next.y = 0;
            p.y = 0;
        }
        v = next;
        Response event = {0};
        if (used < launch->responses) memcpy(&event,events+used*sizeof(event),sizeof(event));
        if (event.index == n && event.kind == RANDOM_REBOUND) {
            if (!rolling) return -1;
            v = event.velocity;
            if (!tail) tail = 1;
            ++used;
        }
        BS2Point3 point = {p.x,p.y/3,p.z};
        BS2Point3 prev = path[n-1];
        BS2Point3 flat = {sub(p.x,prev.x),0,sub(p.z,prev.z)};
        int half = !rolling || bounces > 1 || length(flat) > 29;
        if (half && !(event.index == n && event.kind == HALF_CONTACT)) {
            path[n++] = (BS2Point3){middle(prev.x,point.x),middle(prev.y,point.y),middle(prev.z,point.z)};
            if (n == BS2_TRAJECTORY_LIMIT) return -1;
        }
        if (event.index == n && (event.kind == FULL_CONTACT || (half && event.kind == HALF_CONTACT))) {
            /* CheckTrajectory rejects the trial sample. Retry this index
               with the stadium's reflected point and velocity. */
            p = event.point;
            v = event.velocity;
            ++used;
            continue;
        }
        if (tail && tail++ == 4) break;
        path[n++] = point;
    }
    if (n < 5 || n == BS2_TRAJECTORY_LIMIT || used != launch->responses) return -1;
    /* 0xb73d6: smooth the first five positions with the original spline. */
    BS2Point3 curve[10];
    if (bs2_pitch_bezier(path,5,curve,10,0,0)) return -1;
    for (unsigned i=0;i<5;++i) path[i] = curve[2*i];
    return (int)n;
}

static uint32_t read32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v,p,sizeof(v));
    return v;
}

int bs2_generate_flight(const uint8_t *data, size_t size, int pattern, unsigned *order,
                        BS2Point3 path[BS2_TRAJECTORY_LIMIT], BS2Flight *flight) {
    if (!data || !order || !path || !flight || (unsigned)pattern >= 24 ||
        size < 196 || memcmp(data,"BL01",4)) return -1;
    const uint8_t *group = data+4+8*pattern;
    unsigned variants = read32(group);
    size_t table = read32(group+4);
    if (*order >= variants || table < 196 || table > size || variants > (size-table)/4) return -1;
    size_t offset = read32(data+table+4*(size_t)*order);
    if (offset < table+4*(size_t)variants || offset > size || size-offset < sizeof(Launch)) return -1;
    Launch launch;
    memcpy(&launch,data+offset,sizeof(launch));
    offset += sizeof(launch);
    if (launch.foul > 1 || launch.responses > (size-offset)/sizeof(Response)) return -1;
    int count = solve(&launch,data+offset,path);
    if (count < 0) return -1;
    *flight = (BS2Flight){(const unsigned char *)path,(unsigned)count,launch.foul};
    *order = *order+1 == variants ? 0 : *order+1;
    return 0;
}
