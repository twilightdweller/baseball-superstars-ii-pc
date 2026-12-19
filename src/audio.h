#ifndef BS2_AUDIO_H
#define BS2_AUDIO_H
#include <windows.h>
#include <xaudio2.h>
#include <stdint.h>

enum { SOUND_COUNT=56, EFFECT=0, MUSIC=1 };
typedef struct {
    XAUDIO2_BUFFER clips[SOUND_COUNT];
    IXAudio2 *engine;
    IXAudio2MasteringVoice *master;
    IXAudio2SourceVoice *voice[2];
    int failed;
} Audio;

/* The resource owns the PCM for the lifetime of both XAudio2 voices. */
int audio_load(Audio *audio,const uint8_t *data,size_t bytes);
int audio_open(Audio *audio);
void audio_close(Audio *audio);
void audio_mute(Audio *audio,int muted);
void audio_play(void *user,int id,unsigned volume,unsigned loop);
#endif
