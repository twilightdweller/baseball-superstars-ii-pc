#define WIN32_LEAN_AND_MEAN
#include "audio.h"
#include "program.h"

int audio_load(Audio *audio,const uint8_t *src,size_t size){
    if(!src || size<8 || memcmp(src,"SND1",4))return 0;
    uint32_t count;
    memcpy(&count,src+4,4);
    if(count!=SOUND_COUNT)return 0;
    src+=8;size-=8;
    for(unsigned i=0;i<count;i++){
        if(size<4)return 0;
        uint32_t bytes;
        memcpy(&bytes,src,4);
        src+=4;size-=4;
        if(!bytes || bytes%4 || bytes>size || bytes>XAUDIO2_MAX_BUFFER_BYTES)return 0;
        XAUDIO2_BUFFER clip={0};
        clip.Flags=XAUDIO2_END_OF_STREAM;
        clip.pAudioData=src;clip.AudioBytes=bytes;
        audio->clips[i]=clip;
        src+=bytes;size-=bytes;
    }
    return size==0;
}
void audio_close(Audio *audio){
    for(int i=0;i<2;i++){
        if(audio->voice[i])IXAudio2SourceVoice_DestroyVoice(audio->voice[i]);
        audio->voice[i]=NULL;
    }
    if(audio->master)IXAudio2MasteringVoice_DestroyVoice(audio->master);
    if(audio->engine)IXAudio2_Release(audio->engine);
    audio->master=NULL;audio->engine=NULL;
}
int audio_open(Audio *audio){
    WAVEFORMATEX format={WAVE_FORMAT_PCM,2,44100,44100*4,4,16,0};
    if(FAILED(XAudio2Create(&audio->engine,0,XAUDIO2_DEFAULT_PROCESSOR)) ||
       FAILED(IXAudio2_CreateMasteringVoice(audio->engine,&audio->master,0,0,0,NULL,NULL,
                                           AudioCategory_GameEffects)))goto fail;
    for(int i=0;i<2;i++)
        if(FAILED(IXAudio2_CreateSourceVoice(audio->engine,&audio->voice[i],&format,
                                              XAUDIO2_VOICE_NOPITCH,1.0f,NULL,NULL,NULL)))goto fail;
    audio->failed=0;
    return 1;
fail:
    audio_close(audio);
    return 0;
}
void audio_mute(Audio *audio,int muted){
    if(audio->master && FAILED(IXAudio2MasteringVoice_SetVolume(audio->master,muted?0.0f:1.0f,0)))
        audio->failed=1;
}
static int stop_voice(IXAudio2SourceVoice *voice){
    return SUCCEEDED(IXAudio2SourceVoice_Stop(voice,0,0)) &&
           SUCCEEDED(IXAudio2SourceVoice_FlushSourceBuffers(voice));
}
void audio_play(void *user,int id,unsigned volume,unsigned loop){
    Audio *audio=user;
    if(!audio->master)return;
    if(id==BS2_SOUND_STOP){
        for(int i=0;i<2;i++)if(!stop_voice(audio->voice[i]))audio->failed=1;
        return;
    }
    /* SkeletonUIControllerView.OnSoundPlay and NexusSound.playSound use
       independent music/effect players. The Java volume control has ten steps. */
    IXAudio2SourceVoice *voice=audio->voice[loop?MUSIC:EFFECT];
    if(!volume && loop){
        if(!stop_voice(voice))audio->failed=1;
        return;
    }
    unsigned level=volume/10;
    if(!level || id<0 || id>=SOUND_COUNT)return;
    XAUDIO2_BUFFER clip=audio->clips[id];
    if(loop)clip.LoopCount=XAUDIO2_LOOP_INFINITE;
    if(!stop_voice(voice) ||
       FAILED(IXAudio2SourceVoice_SetVolume(voice,min(level,10u)/10.0f,0)) ||
       FAILED(IXAudio2SourceVoice_SubmitSourceBuffer(voice,&clip,NULL)) ||
       FAILED(IXAudio2SourceVoice_Start(voice,0,0)))audio->failed=1;
}
