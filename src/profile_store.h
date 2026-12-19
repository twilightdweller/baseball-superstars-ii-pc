#ifndef BS2_PROFILE_STORE_H
#define BS2_PROFILE_STORE_H
#include "program.h"

/* One Windows writer owns both generations for the lifetime of the game. */
typedef struct ProfileStore ProfileStore;
enum { STORE_OK, STORE_RECOVERED, STORE_BUSY, STORE_INVALID, STORE_IO };
int bs2_store_open(ProfileStore **out);
const BS2Profile *bs2_store_current(const ProfileStore *store);
int bs2_store_commit(ProfileStore *store,const BS2Profile *profile);
void bs2_store_close(ProfileStore *store);
#endif
