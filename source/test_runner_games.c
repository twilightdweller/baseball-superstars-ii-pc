/* Exercise the real viewer's private state machine without waiting for wall time.
   Only this test executable substitutes the clock. The DLL comparison separately
   checks field updates against the original ARM routines. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static DWORD simulated_ms;
#define GetTickCount() simulated_ms
#define WinMain viewer_entry
#include "src/pitch_viewer.c"
#undef WinMain
#undef GetTickCount

static int runners_on_base(void){
    return !!at_bat.first_base_slot+!!at_bat.second_base_slot+!!at_bat.third_base_slot;
}

static int retry_cpu_turn(void){
    reset_appearance();
    replay();
    phase=COMPLETE;
    at_bat.play[6]=3;
    at_bat.batter_reserved=at_bat.reserved_slot=1;
    BS2AtBat batter=at_bat;
    BS2Game previous=game;
    size_t size=field_image_size;
    field_image_size=0;
    take_or_restart();
    field_image_size=size;
    if(!cpu_error || !ready || phase!=COMPLETE || game_break || game_final ||
       memcmp(&at_bat,&batter,sizeof batter) || memcmp(&game,&previous,sizeof previous))return 1;
    take_or_restart();
    if(cpu_error || !game_break || at_bat.play[0x12f]!=2 || !game.home_pitches)return 1;
    puts("A failed CPU turn preserved the third out and resumed on retry.");
    return 0;
}

static int play_games(HWND window,int targets,int games){
    unsigned commands=0,breaks=0,checked=0,cpu_pitches=0;
    srand(1);
    for(int index=0;index<games;index++){
        reset_appearance();
        replay();
        for(int action=0;action<600 && !game_final;action++){
            unsigned previous_home=at_bat.play[0x143];
            take_or_restart();
            if(game_break)++breaks;
            if(game_break || game_final){
                if(swing_seed!=game.cpu_seed || previous_home+game.home_runs!=at_bat.play[0x143] ||
                   ((game_break || at_bat.play[9]) && !game.home_pitches)){
                    fprintf(stderr,"CPU turn mismatch in game %d, action %d\n",index,action);
                    return 1;
                }
                cpu_pitches+=game.home_pitches;
            }
            if((game_break || game_final) && (runners_on_base() || (game_break && at_bat.play[6]))){
                fprintf(stderr,"Uncleared inning in game %d, action %d\n",index,action);
                return 1;
            }
            int pitched=phase==DELIVERY;
            int runners=runners_on_base(),out_count=at_bat.play[6],score=at_bat.play[0x142];
            /* Game zero is an Auto baseline. Vary only input timing and
               direction. The game's own random stream starts at seed 12. */
            unsigned press=(unsigned)(index*13+action*7)%43+1;
            int sent=0;
            if(phase==DELIVERY && action%3){
                simulated_ms+=20u*(index?14u+(unsigned)(rand()%3):15u);
                swing();
            }
            for(int tick=0;tick<720 && ready && phase!=AIM && phase!=COMPLETE && phase!=FOUL;tick++){
                simulated_ms+=20;
                update_appearance();
                if(index && !sent && can_run() && live_tick>=press){
                    int control=targets?BS2_RUN_FIRST+(action+index)%4:
                                (action+index)%2?BS2_RUN_RETURN:BS2_RUN_ADVANCE;
                    send_runner_control(window,control);
                    sent=1;
                    ++commands;
                }
            }
            if(!ready || cpu_error || retry_available() || (phase!=AIM && phase!=FOUL && phase!=COMPLETE)){
                fprintf(stderr,"targets=%d game=%d action=%d inning=%u slot=%u seed=%u pattern=%d tick=%u %s\n",
                        targets,index,action,(unsigned)at_bat.play[0x12f],at_bat.batting_slot+1u,
                        swing_seed,contact_pattern,live_tick,pitch_result());
                return 1;
            }
            /* Check every completed appearance before the third out, including
               Auto and walks. A runner can score, be put out or stay on base. */
            if(pitched && phase==COMPLETE && at_bat.play[6]<3){
                int occupied=runners_on_base();
                int outs=at_bat.play[6]-out_count,runs=at_bat.play[0x142]-score;
                if(outs<0 || runs<0 || runners+1!=occupied+outs+runs){
                    fprintf(stderr,"Game %d action %d: %d runners plus batter became %d on, %d out, %d scored\n",
                            index,action,runners,occupied,outs,runs);
                    return 1;
                }
                ++checked;
                /* Strikeouts never enter the field. Its runner manager can
                   still hold last inning's records until the next contact. */
                if(game_result==GAME_STRIKEOUT)continue;
                uint32_t bases[4];
                int count=bs2_field_runner_positions(live_field,bases);
                if(count!=occupied){
                    fprintf(stderr,"Game %d action %d ended with %d runners on %d bases\n",index,action,count,occupied);
                    return 1;
                }
            }
        }
        if(!game_final){
            fprintf(stderr,"Game %d failed to finish within 600 actions\n",index);
            return 1;
        }
    }
    printf("%d games, %u %s commands, %u inning changes, %u CPU pitches and %u runner checks completed without retries.\n",
           games,commands,targets?"base":"team",breaks,cpu_pitches,checked);
    fflush(stdout);
    return !commands || !breaks || !checked;
}

int main(void){
    game_mode=taking=fixed_practice_seed=1;
    practice_seed=12;
    reset_appearance();
    WNDCLASSA wc={0};
    wc.lpfnWndProc=proc;
    wc.hInstance=GetModuleHandleA(NULL);
    wc.lpszClassName="BS2RunnerTests";
    if(!RegisterClassA(&wc))return 1;
    HWND window=CreateWindowExA(0,wc.lpszClassName,"",WS_OVERLAPPEDWINDOW,
                                0,0,480,320,NULL,NULL,wc.hInstance,NULL);
    if(!window)return 1;
    int failed=retry_cpu_turn() || play_games(window,0,16) || play_games(window,1,9);
    DestroyWindow(window);
    return failed;
}
