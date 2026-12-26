/* Run the actual XAudio2 engine with a muted master. Meter the game channels
   before master volume so the test neither plays nor records desktop sound. */
#define WIN32_LEAN_AND_MEAN
#define COBJMACROS
#include "audio.h"
#include <xaudio2fx.h>
#include <stdio.h>
#include "program.h"

#define CHECK(expr) do{if(!(expr)){fprintf(stderr,"Failed line %d: %s\n",__LINE__,#expr);return 1;}}while(0)

static int meter(IXAudio2SourceVoice *voice){
    IUnknown *effect=NULL;
    if(FAILED(CreateAudioVolumeMeter(&effect)))return 0;
    XAUDIO2_EFFECT_DESCRIPTOR descriptor={effect,TRUE,2};
    XAUDIO2_EFFECT_CHAIN chain={1,&descriptor};
    HRESULT hr=IXAudio2SourceVoice_SetEffectChain(voice,&chain);
    IUnknown_Release(effect);
    return SUCCEEDED(hr);
}
static float peak(IXAudio2SourceVoice *voice){
    float channels[2]={0};
#ifdef __MINGW32__
    /* MinGW declares CreateAudioVolumeMeter but omits its packed result. */
    struct __attribute__((packed)) {float *peak,*rms;UINT32 count;} levels={channels,NULL,2};
#else
    XAUDIO2FX_VOLUMEMETER_LEVELS levels={channels,NULL,2};
#endif
    if(FAILED(IXAudio2SourceVoice_GetEffectParameters(voice,0,&levels,sizeof levels)))return 0;
    return max(channels[0],channels[1]);
}
static XAUDIO2_VOICE_STATE state(IXAudio2SourceVoice *voice){
    XAUDIO2_VOICE_STATE result;
    IXAudio2SourceVoice_GetState(voice,&result,0);
    return result;
}
int main(int argc,char **argv){
    FILE *file=NULL;
    CHECK(argc==2 && !fopen_s(&file,argv[1],"rb"));
    CHECK(!fseek(file,0,SEEK_END));
    long length=ftell(file);
    CHECK(length>12);
    rewind(file);
    size_t size=(size_t)length;
    uint8_t *data=malloc(size);
    CHECK(data && fread(data,1,size,file)==size);
    fclose(file);
    Audio audio={0};
    CHECK(!audio_load(&audio,data,7) && !audio_load(&audio,data,size-1));
    uint8_t saved=data[8];
    data[8]|=1;
    CHECK(!audio_load(&audio,data,size));
    data[8]=saved;
    CHECK(audio_load(&audio,data,size));
    for(unsigned i=0;i<SOUND_COUNT;i++){
        const XAUDIO2_BUFFER *clip=&audio.clips[i];
        unsigned j=0;
        while(j<clip->AudioBytes && !clip->pAudioData[j])j++;
        CHECK(j<clip->AudioBytes);
    }
    printf("%d nonempty PCM clips, truncated and misaligned audio rejected.\n",SOUND_COUNT);
    CHECK(SUCCEEDED(CoInitializeEx(NULL,COINIT_MULTITHREADED)));
    if(!audio_open(&audio)){
        puts("No XAudio2 output available. Playback test skipped.");
        audio_play(&audio,1,100,1);
    }else{
        audio_mute(&audio,1);
        IXAudio2SourceVoice *music=audio.voice[MUSIC],*effect=audio.voice[EFFECT];
        float volume=1.0f,mp=0,ep=0;
        IXAudio2MasteringVoice_GetVolume(audio.master,&volume);
        CHECK(volume==0.0f);
        CHECK(!audio.failed && meter(music) && meter(effect));
        audio_play(&audio,SOUND_COUNT,100,1);
        CHECK(!state(music).BuffersQueued);
        audio_play(&audio,1,100,1);
        audio_play(&audio,33,59,0);
        IXAudio2SourceVoice_GetVolume(effect,&volume);
        CHECK(volume==0.5f);
        for(int i=0;i<150 && (!mp || !ep);i++){
            Sleep(10);
            float m=peak(music),e=peak(effect);
            if(m>mp)mp=m;
            if(e>ep)ep=e;
        }
        printf("Muted XAudio2 output, menu peak %.5f, contact peak %.5f.\n",mp,ep);
        CHECK(mp>0 && ep>0);
        audio_play(&audio,32,100,0);
        audio_play(&audio,1,0,1);
        Sleep(75);
        CHECK(!state(music).BuffersQueued && state(effect).BuffersQueued==1);
        audio_play(&audio,33,100,1);
        UINT64 length_frames=audio.clips[33].AudioBytes/4;
        for(int i=0;i<150 && state(music).SamplesPlayed<=length_frames;i++)Sleep(10);
        CHECK(state(music).BuffersQueued==1 && state(music).SamplesPlayed>length_frames);
        audio_play(&audio,BS2_SOUND_STOP,0,0);
        Sleep(75);
        CHECK(!audio.failed && !state(music).BuffersQueued && !state(effect).BuffersQueued);
        audio_mute(&audio,0);
        IXAudio2MasteringVoice_GetVolume(audio.master,&volume);
        CHECK(!audio.failed && volume==1.0f);
        puts("Simultaneous playback, replacement, gain, loop, music stop, all stop and mute passed.");
    }
    audio_close(&audio);
    CoUninitialize();
    free(data);
    return 0;
}
