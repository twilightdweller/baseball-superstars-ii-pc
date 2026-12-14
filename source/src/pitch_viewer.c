#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include "menu.h"
#include "pitch_path.h"
#include "pitch_scene.h"
#include "camera.h"
#include "taken_pitch.h"
#include "batting.h"
#include "game.h"
#include "live_field.h"
#include "field_raster.h"
#include "pitch_rules.h"
#include "batted_flight.h"
#include "force_play.h"
#include "home_run.h"
#include "ball_motion.h"
#include "trajectory.h"
#include <string.h>
#include <stdlib.h>
#include "pitch_records.h"
static BS2Point3 path[4099],controls[50];
static BS2Projection camera;
static int selected=0,preset=1,frames=0,ready=0;
static DWORD started;
static BS2AtBat at_bat;
static BS2StrikeZone zone;
enum PitchPhase { AIM, DELIVERY, JUDGMENT, COMPLETE, BATTED, CONTACT, FOUL, FIELDING, FIELD_COMPLETE, WALKING, WALK_COMPLETE };
static enum PitchPhase phase;
static int taking, aim, pitch_number, last_call, wheel_delta;
static DWORD judge_started, swing_started, contact_started;
static unsigned variant_order[24];
static BS2Flight flight;
static BS2Point3 flight_path[BS2_TRAJECTORY_LIMIT];
static BS2MovingBall moving_ball;
static unsigned motion_ticks;
static const unsigned char *flight_data;
static size_t flight_size, fly_size;
static const uint8_t *fly_data;
static BS2LiveField *live_field;
static BS2FieldArt field_art;
static const uint8_t *field_image;
static size_t field_image_size;
static unsigned live_tick, outs_before;
static char field_error[160];
static struct {
 BS2LiveField *field;
 BS2AtBat batter;
 uint32_t seed;
 unsigned order[24];
 int pitch;
} before_pitch;
static BS2FlyOut field;
static BS2OccupiedFly occupied_fly;
static BS2FlyState fly_state;
static const uint8_t *occupied_fly_data;
static size_t occupied_fly_size;
static int is_occupied_fly;
static BS2GroundPlay ground;
static BS2GroundDefense ground_defense;
static const uint8_t *ground_data;
static size_t ground_size;
static int is_ground, is_force, is_homer, ara_single;
static unsigned consecutive_walks;
static const char *const homer_name[]={"Solo home run","Two-run home run","Three-run home run","Grand slam"};
static BS2HomeRun homer;
static BS2HomeRunState homer_state;
static const uint8_t *homer_data;
static size_t homer_size;
static BS2WalkPlay walk_play;
static BS2Walk walk;
static const uint8_t *walk_data;
static size_t walk_size;
static BS2ForcePlay force_play;
static BS2ForceDefense force_defense;
static const uint8_t *force_data;
static size_t force_size;
static int have_field, advanced_lineup, first_preset;
static DWORD field_started;
static const char *const fielders[] = {"Pitcher", "Catcher", "First baseman", "Second baseman",
 "Third baseman", "Shortstop", "Outfielder", "Outfielder", "Outfielder"};
static int swing_frame = -1, swing_checked, contact_pattern;
static uint32_t swing_seed;
static int game_mode, game_final, game_break, game_result, pickoff, cpu_error;
static unsigned runs_added, runs_before_pitch;
static uint8_t previous_inning[2];
static BS2Point2 cpu_target;
static BS2Game game;
static const uint8_t *match_data;
static size_t match_size;
static const char *const results[]={"Foul ball","Fly out","Ground out","Sacrifice","Single","Double",
 "Triple","Home run","Walk","Strikeout","Force out","Double play","Sacrifice fly"};
static int fixed_practice_seed;
static uint32_t practice_seed = 1u;
static BS2Point2 bat_offset;
static const char *call_name[] = {"Ready", "Called strike", "Ball", "Walk", "", "Called strikeout"};

static void reset_appearance(void) {
 bs2_field_close(before_pitch.field);before_pitch.field=NULL;
 bs2_field_close(live_field);
 live_field=game_mode && field_image?bs2_field_open(field_image,field_image_size):NULL;
 field_error[0]=0;
 at_bat = (BS2AtBat){0};
 consecutive_walks=0; ara_single=0; have_field=0; advanced_lineup=0; first_preset=preset;
 at_bat.play[0x12d] = 9;
 swing_frame = -1; swing_checked = 0; swing_seed = fixed_practice_seed ? practice_seed : GetTickCount();
 aim = 0; pitch_number = 0; last_call = 0; phase = AIM;
 game_break=game_final=pickoff=cpu_error=0;
 cpu_target=(BS2Point2){0};
 if(game_mode && match_data){
  preset=first_preset=1;
  selected=0;
  memset(variant_order,0,sizeof(variant_order));
  if(bs2_game_start(&game,&at_bat,match_data,match_size,swing_seed))game.data=NULL;
 }
}

/* Statistics recording is outside this single-appearance viewer. */
static void flow_effect(void *context, int effect) { (void)context; (void)effect; }
static HDC canvas;
static HBITMAP bitmap,previous_bitmap;
static HDC art_dc;
static HBITMAP fields[2],swings[2],ball_image;
enum { FIELD_RIGHT = 101, FIELD_LEFT, PITCH_BALL, SWING_RIGHT, SWING_LEFT };
static HFONT font,previous_font;
static int px(BS2Point2 p){return p.x/262144;}
static int py(BS2Point2 p){return p.y/262144;}
static void replay(void){
 const PitchRecord *r=&records[selected];BS2PitchSpec spec={0};
 spec.count=r->count;spec.frames=r->frames;spec.style=r->style;spec.coordinate_format=1;spec.kind=r->kind;
 spec.target=r->points[r->count-1];
 if(game_mode){
  if(!game.data || !live_field || field_error[0]){ready=0;return;}
  spec.target.x+=cpu_target.x*262144;
  spec.target.y+=cpu_target.y*262144;
 }else if(taking)spec.target.x+=aim*262144;
 ready=bs2_camera_from_figure(figure,sizeof(figure),preset,&camera)==0 &&
       bs2_pitch_release(figure,sizeof(figure),r->style,preset==0,&spec.release)==0 &&
       bs2_pitch_path(&spec,r->points,controls,path)==0;
 if(taking && ready)
  ready=bs2_strike_zone(figure,sizeof(figure),&camera,&zone)==0 &&
        bs2_batting_offset(figure,sizeof(figure),&camera,&spec.target,&bat_offset)==0;
 frames=r->frames+3;started=GetTickCount();
}
/* A manual retry never awards a hit, run or out. Let long plays continue
   running until the player chooses to restore the start of the pitch. */
static int retry_available(void){
 return game_mode && before_pitch.field && (field_error[0] ||
        ((phase==FIELDING || phase==WALKING || phase==BATTED) && live_tick>=600));
}
static int prepare_field(void){
 bs2_field_close(before_pitch.field);
 before_pitch.field=bs2_field_copy(live_field);
 return bs2_field_runner_control(live_field,BS2_RUN_AUTO);
}
static void take_or_restart(void) {
 if(retry_available()){
  bs2_field_close(live_field);live_field=before_pitch.field;before_pitch.field=NULL;
  at_bat=before_pitch.batter;swing_seed=before_pitch.seed;pitch_number=before_pitch.pitch;
  memcpy(variant_order,before_pitch.order,sizeof variant_order);
  field_error[0]=0;phase=AIM;swing_checked=0;swing_frame=-1;last_call=0;
  runs_added=live_tick=0;cpu_target=(BS2Point2){0};replay();return;
 }
 if(game_mode && phase==COMPLETE){
  if(!ready)return;
  if(game_final){reset_appearance();replay();return;}
  if(!game_break){
   /* UpdateInning clears the oldest column before the break is drawn. */
   memcpy(previous_inning,at_bat.play+0x130+2*((at_bat.play[0x12f]+1)%9),2);
   /* bb_rand is shared by pitching, defense and the CPU batting turn. */
   BS2Game turn=game;
   turn.cpu_seed=swing_seed;
   int next=bs2_game_next(&turn,&at_bat,field_image,field_image_size);
   cpu_error=next<0;
   if(cpu_error)return;
   game=turn;
   swing_seed=game.cpu_seed;
   if(next==2){game_final=1;return;}
   preset=at_bat.batting_slot%2 ? 2 : 1;
   swing_frame=-1; swing_checked=0; have_field=0;
   pitch_number=last_call=0;
   cpu_target=(BS2Point2){0};
   replay();
   if(next==1){consecutive_walks=0;ara_single=0;game_break=1;return;}
  }
  game_break=0;phase=AIM;return;
 }
 if(phase==WALK_COMPLETE || phase==FIELD_COMPLETE || (phase==COMPLETE && last_call==5)){
  consecutive_walks=phase==WALK_COMPLETE?consecutive_walks+1:0;
  ara_single=phase==FIELD_COMPLETE && is_ground && !is_force && preset==1 &&
             field.group==4 && field.order==0 && at_bat.first_base_slot==at_bat.batting_slot+1;
  if(at_bat.play[6]<3 && bs2_begin_next_batter(&at_bat)==0){
   advanced_lineup=1;
   preset=at_bat.batting_slot%2 ? 3-first_preset : first_preset;
   swing_frame=-1; swing_checked=0; have_field=0;
   aim=0; pitch_number=0; last_call=0; phase=AIM;
  }else{preset=first_preset;reset_appearance();}
  replay();return;
 }
 if(phase==COMPLETE || phase==CONTACT){reset_appearance();replay();return;}
 if((phase==AIM || phase==FOUL) && ready){
  wheel_delta=0;
  if(game_mode){
   before_pitch.batter=at_bat;before_pitch.seed=swing_seed;before_pitch.pitch=pitch_number;
   memcpy(before_pitch.order,variant_order,sizeof variant_order);
   int target=bs2_game_target(&game,&at_bat,&swing_seed,&cpu_target);
   if(target<0){ready=0;return;}
   pickoff=target==4;
   if(pickoff){phase=AIM;return;}
   replay();
   if(!ready)return;
   runs_added=0;
   runs_before_pitch=at_bat.play[0x142];
   if(bs2_field_prepare_pitch(live_field,&at_bat)){ready=0;return;}
  }
  bs2_begin_normal_pitch(&at_bat);
  at_bat.play[0x11]=at_bat.play[0x1c]=0;
  swing_frame=-1; swing_checked=0; started=GetTickCount(); ++pitch_number; phase=DELIVERY;
 }
}

static void swing(void) {
 if(phase!=DELIVERY || swing_frame>=0)return;
 DWORD now=GetTickCount();
 unsigned tick=(now-started)/20u;
 if(tick>(unsigned)records[selected].frames)return;
 swing_frame=(int)tick; swing_started=now;
}

static int slot_preset(unsigned slot) {
 return (slot-1)%2 ? 3-first_preset : first_preset;
}

static void describe_bases(char *out, size_t size, const char *separator) {
 if(at_bat.play[6]==3)return;
 const char *names[]={"first","second","third"};
 unsigned slots[]={at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot};
 for(unsigned i=0;i<3;++i){
  if(!slots[i])continue;
  size_t used=strlen(out);
  snprintf(out+used,size-used,"%sOn %s: %s",used?separator:"",names[i],slot_preset(slots[i])==1?"Ara":"Medica");
 }
}

static const char *pitch_result(void) {
 if(game_mode){
  if(field_error[0])return field_error;
  if(cpu_error)return "CPU turn failed. Click to retry";
  if(phase==FIELDING)return "Fielding";
  if(game_final)return at_bat.play[0x142]>at_bat.play[0x143]?"Final - You win":"Final - CPU wins";
  if(game_break)return "Inning break";
  if(pickoff)return "Pickoff requested - skipped";
  if(phase==COMPLETE)return results[game_result];
 }
 if(game_mode && phase==WALKING)return "Ball four - runners advancing";
 if(phase==BATTED)return "Ball in play";
 if(is_homer && (phase==FIELD_COMPLETE || phase==FIELDING))
  return homer_state.tick>=homer.call_tick?"Home run":"Ball in play";
 if(is_force && (phase==FIELD_COMPLETE || phase==FIELDING)){
  if(force_defense.outs_made==2)return "Double play";
  if(force_defense.outs_made==1)return force_play.second_tick?"Force out at second":"Ground out";
  return "Fielding";
 }
 if(phase==FIELD_COMPLETE || (phase==FIELDING && (at_bat.play[0xb]==13 ||
    (is_ground && ground_defense.received_tick && at_bat.first_base_slot))))
  return !is_ground?"Fly out":at_bat.first_base_slot?"Safe at first":"Ground out";
 if(phase==FIELDING)return "Fielding";
 if(phase==CONTACT)return "Contact";
 if(phase==FOUL)return "Foul ball";
 if(phase==DELIVERY)return swing_frame>=0?"Swing":"In flight";
 if(swing_frame>=0 && last_call==1)return "Swinging strike";
 if(swing_frame>=0 && last_call==5)return "Swinging strikeout";
 return call_name[last_call];
}

static void field_failure(const char *stage){
 uint32_t address=0,pc=bs2_field_fault(live_field,&address);
 if(pc || address)snprintf(field_error,sizeof field_error,"Field error at %08lx (address %08lx)",(unsigned long)pc,(unsigned long)address);
 else snprintf(field_error,sizeof field_error,
  "Field error (%s) pattern %d tick %u result %u slot %u bases %u/%u/%u outs %u/%u",
  stage,contact_pattern,live_tick,at_bat.play[11],at_bat.batting_slot+1,
  at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot,outs_before,at_bat.play[6]);
 ready=0;phase=AIM;
}
static void advance_live_field(unsigned target){
 while(live_tick<target){
  int next=bs2_field_tick(live_field,&at_bat);
  ++live_tick;
  if(next<0){field_failure("tick");return;}
  if(!next)continue;
  swing_seed=bs2_field_seed(live_field);
  uint8_t *p=at_bat.play;
  unsigned batter=at_bat.batting_slot+1u;
  runs_added=p[0x142]-runs_before_pitch;
  if(next==16 || p[11]==7){game_result=GAME_FOUL;phase=FOUL;return;}
  if(phase==WALKING){game_result=GAME_WALK;++game.walks;}
  else if(p[6]>=outs_before+2)game_result=GAME_DOUBLE_PLAY;
  else if(p[6]>outs_before){
   if(at_bat.first_base_slot==batter || at_bat.second_base_slot==batter || at_bat.third_base_slot==batter)game_result=GAME_FORCE;
   else if(p[0x1f])game_result=runs_added?GAME_SAC_FLY:GAME_FLY;
   else game_result=GAME_GROUND;
  }else{
   if(at_bat.third_base_slot==batter)game_result=GAME_TRIPLE;
   else if(at_bat.second_base_slot==batter)game_result=GAME_DOUBLE;
   else if(at_bat.first_base_slot==batter)game_result=GAME_SINGLE;
   else if(runs_added){game_result=GAME_HOMER;++game.homers;}
   else {field_failure("outcome");return;}
   ++game.hits;
  }
  ++game.appearances;phase=COMPLETE;return;
 }
}
static void update_appearance(void) {
 DWORD now=GetTickCount();
 int tick=(int)((now-started)/20u), judge=records[selected].frames-1;
 if(phase==DELIVERY && swing_frame>=0 && !swing_checked && tick>swing_frame){
  swing_checked=1;
  contact_pattern=bs2_swing_pattern(preset==1,judge,swing_frame,bat_offset,&swing_seed);
  if(contact_pattern==BS2_INVALID_SWING){ready=0;phase=AIM;return;}
  at_bat.play[0x11]=(uint8_t)(contact_pattern!=BS2_SWING_MISS);
  if(at_bat.play[0x11]){
   unsigned order=variant_order[contact_pattern];
   if(!game_mode && bs2_generate_flight(flight_data,flight_size,contact_pattern,&variant_order[contact_pattern],flight_path,&flight)){
    ready=0; phase=AIM; return;
   }
   if(game_mode){
    if(prepare_field() || bs2_field_begin_game(live_field,&at_bat,contact_pattern,&variant_order[contact_pattern],swing_seed,&flight)){field_failure("contact");return;}
    if(bs2_start_ball(&moving_ball,&flight)){field_failure("ball");return;}
    bs2_move_ball(&moving_ball);
    motion_ticks=1;contact_started=now;
    outs_before=at_bat.play[6];live_tick=0;field_started=now;phase=BATTED;
    advance_live_field(1);return;
   }
   is_ground=(contact_pattern>=BS2_GROUND_OUT && contact_pattern<BS2_GROUND_OUT+3) ||
             (contact_pattern>=BS2_SINGLE && contact_pattern<BS2_DOUBLE);
   is_occupied_fly=is_force=is_homer=0;
   unsigned slots[]={at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot};
   unsigned occupied=0;
   while(occupied<3 && slots[occupied])++occupied;
   /* Accept only the consecutive walks and alternating lineup used in the
      ARM comparisons. Slot nine can wrap to another copy of the same player. */
   int supported=!occupied || consecutive_walks==occupied || (occupied==1 && ara_single);
   for(unsigned i=0;i<3;++i){
    if(i<occupied && slot_preset(slots[i])!=(i%2?preset:3-preset))supported=0;
    if(i>=occupied && slots[i])supported=0;
   }
   if(occupied && !is_ground && contact_pattern<BS2_HOME_RUN){
    for(unsigned i=0;i<occupied;++i)
     if(slots[i]!=(at_bat.batting_slot+8u-i)%9+1)supported=0;
   }
   if(contact_pattern>=BS2_HOME_RUN){
    have_field=supported?bs2_find_home_run(homer_data,homer_size,contact_pattern,order,preset==1,occupied,&homer):0;
    if(have_field==1){is_homer=1;homer_state=(BS2HomeRunState){0};}
   }
   else if(occupied && !is_ground){
    have_field=supported?bs2_find_occupied_fly(occupied_fly_data,occupied_fly_size,contact_pattern,
        order,preset==1,at_bat.play[6],occupied,ara_single,&occupied_fly):0;
    if(have_field==1){
     field=occupied_fly.field;
     fly_state=(BS2FlyState){0};
     is_occupied_fly=1;
    }
   }
   else if(at_bat.second_base_slot || at_bat.third_base_slot)have_field=0;
   else if(at_bat.first_base_slot){
    int lead_preset=slot_preset(at_bat.first_base_slot);
    have_field=bs2_find_force_play(force_data,force_size,contact_pattern,order,preset==1,
                                  lead_preset==1,&at_bat,&force_play);
    if(have_field==1){
     is_force=1;field=force_play.field;
     force_defense=(BS2ForceDefense){0};
    }
   }
   else if(is_ground){
    have_field=bs2_find_ground_play(ground_data,ground_size,contact_pattern,order,preset==1,at_bat.play[6],&ground);
    ground_defense=(BS2GroundDefense){0};
    if(have_field==1)field=ground.field;
    else if(!have_field && contact_pattern>=BS2_SINGLE){
     /* Some single patterns are caught in flight before the first bounce. */
     have_field=bs2_find_fly_out(fly_data,fly_size,contact_pattern,order,preset==1,at_bat.play[6],&field);
     if(have_field==1)is_ground=0;
    }
   }else have_field=bs2_find_fly_out(fly_data,fly_size,contact_pattern,order,preset==1,at_bat.play[6],&field);
   if(have_field<0){ready=0;phase=AIM;return;}
   if(bs2_start_ball(&moving_ball,&flight)){ready=0;phase=AIM;return;}
   bs2_move_ball(&moving_ball);motion_ticks=1;
   contact_started=now; phase=BATTED; return;
  }
 }
 if(phase==DELIVERY && tick>=judge+2){
  last_call=bs2_judge_unhit_curve(&at_bat,swing_frame>=0,path,(size_t)frames,&camera,&zone);
  if(last_call<1){last_call=0;ready=0;phase=AIM;return;}
  judge_started=now;phase=JUDGMENT;
 }
 if(phase==BATTED){
  unsigned elapsed_ticks=(now-contact_started)/20u+1;
  while(motion_ticks<elapsed_ticks && !moving_ball.stopped){
   bs2_move_ball(&moving_ball);
   ++motion_ticks;
  }
 }
 /* Finish the recovered swing while defense runs on the same clock. */
 if(game_mode && phase==BATTED){
  unsigned swing_tick=(now-swing_started)/20u;
  if(swing_tick && bs2_swing_art_frame(preset==1,swing_tick)==
                   bs2_swing_art_frame(preset==1,swing_tick-1))phase=FIELDING;
  advance_live_field((now-field_started)/20u+1);
  return;
 }
 if(phase==BATTED && (now-contact_started)/20u>=flight.count){
  if(have_field){
   at_bat.play[0xb]=at_bat.play[0x1e]=at_bat.play[0x1f]=0;
   field_started=contact_started+flight.count*20u;phase=FIELDING;
  }
  else if(!at_bat.first_base_slot && !at_bat.second_base_slot && !at_bat.third_base_slot && flight.untouched_foul){
   at_bat.play[0x1c]=1;
   bs2_increment_strike_to_two(at_bat.play); /* EndOfDefense, 0x16cb58. */
   phase=FOUL;
  }else phase=CONTACT;
 }
 if(game_mode && (phase==FIELDING || phase==WALKING)){advance_live_field((now-field_started)/20u+1);return;}
 if(phase==FIELDING){
  unsigned field_tick=(now-field_started)/20u+1;
  int next;
  if(is_homer)next=bs2_step_home_run(&at_bat,&homer_state,&homer,field_tick);
  else if(is_force)next=bs2_step_force_play(&at_bat,&force_defense,&force_play,force_data,force_size,field_tick);
  else if(is_ground)next=bs2_step_ground_play(&at_bat,&ground_defense,&ground,ground_data,ground_size,field_tick);
  else if(is_occupied_fly)next=bs2_step_occupied_fly(&at_bat,&fly_state,&occupied_fly,
                                                     occupied_fly_data,occupied_fly_size,field_tick);
  else next=bs2_step_fly_out(&at_bat,&field,field_tick);
  if(next<0){ready=0;phase=AIM;}
  else if(next)phase=FIELD_COMPLETE;
 }
 if(phase==JUDGMENT){
  int state=bs2_taken_pitch_next_state(&at_bat,(now-judge_started)/20u,flow_effect,NULL);
  if(state<0){ready=0;phase=AIM;}
  else if(game_mode && state==24 && last_call==3){
   if(prepare_field() || bs2_field_begin_game(live_field,&at_bat,-1,NULL,swing_seed,NULL)){field_failure("walk");return;}
   outs_before=at_bat.play[6];live_tick=0;field_started=judge_started+31u*20u;phase=WALKING;
   advance_live_field(1);return;
  }
  else if(game_mode && state>0 && at_bat.batter_reserved){
   unsigned before=at_bat.play[0x142];
   game_result=bs2_game_judged(&game,&at_bat);
   if(game_result<0){ready=0;phase=AIM;return;}
   runs_added=at_bat.play[0x142]-before;
   phase=COMPLETE;
  }
  else if(state==24 && last_call==3){
   unsigned slots[]={at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot};
   unsigned count=1,players=preset==1;
   for(unsigned i=0;i<3 && slots[i];++i){
    if(slot_preset(slots[i])==1)players|=1u<<count;
    ++count;
   }
   if(bs2_find_walk(walk_data,walk_size,count,players,&walk_play)<0){ready=0;phase=AIM;return;}
   walk=(BS2Walk){0};field_started=judge_started+31u*20u;phase=WALKING;
  }
  else if(state>0)phase=at_bat.batter_reserved?COMPLETE:AIM;
 }
 if(phase==WALKING){
  int next=bs2_step_walk(&at_bat,&walk,&walk_play,(now-field_started)/20u+1);
  if(next<0){ready=0;phase=AIM;}
  else if(next)phase=WALK_COMPLETE;
 }
}

static void describe_contact(char *text, size_t size) {
 static const char *const name[]={"Fly out","Ground out",NULL,"Foul ball",NULL,"Single","Double","Home run"};
 static const char *const side[]={"",", left",", right"};
 snprintf(text,size,"%s pattern%s",name[contact_pattern/3],side[contact_pattern%3]);
}

static void update_title(HWND window) {
 char title[256], detail[64]="";
 if(game_mode){
  snprintf(title,sizeof(title),"BS2 Batter Game | Inning %u | Score %u-%u | Slot %u | Pitch %d | %s | Balls %u, Strikes %u, Outs %u%s",
   (unsigned)at_bat.play[0x12f],(unsigned)at_bat.play[0x142],(unsigned)at_bat.play[0x143],
   (unsigned)at_bat.batting_slot+1,pitch_number,pitch_result(),(unsigned)at_bat.play[5],(unsigned)at_bat.play[4],
   (unsigned)at_bat.play[6],!ready?" | Error":phase==COMPLETE?" | Complete":phase==AIM || phase==FOUL?" | Ready":"");
  describe_bases(title,sizeof(title)," | ");
  SetWindowTextA(window,title);return;
 }
 if(!taking){SetWindowTextA(window,"BS2 Pitch Motion");return;}
 if(phase==CONTACT && (at_bat.first_base_slot || at_bat.second_base_slot || at_bat.third_base_slot))snprintf(detail,sizeof(detail),"Occupied-base play unresolved");
 else if(phase==CONTACT)describe_contact(detail,sizeof(detail));
 if(phase==FIELD_COMPLETE){
  const char *play=is_homer?homer_name[homer.occupied]:is_force?(force_play.second_tick?"Out at second and first":"Out at first"):fielders[field.fielder];
  if(is_occupied_fly && occupied_fly.score_tick)play="Sacrifice fly";
  else if(is_occupied_fly && field.out_tick<field.catch_tick)play="Infield fly";
  if(is_ground && !is_force)play=at_bat.first_base_slot?"Reached first":"Out at first";
  snprintf(detail,sizeof(detail),"%s | %s",play,at_bat.play[6]==3?"Side retired":"Next batter ready");
 }
 if(phase==COMPLETE && last_call==5 && at_bat.play[6]==3)
  snprintf(detail,sizeof(detail),"Side retired");
 if(phase==AIM && advanced_lineup && pitch_number==0)snprintf(detail,sizeof(detail),"Slot %u: %s",
  (unsigned)at_bat.batting_slot+1,preset==1?"Ara":"Medica");
 snprintf(title,sizeof(title),"BS2 At-Bat | Pitch %d | %s | Balls %u, Strikes %u, Outs %u%s%s%s",
          pitch_number,pitch_result(),
          (unsigned)at_bat.play[5],(unsigned)at_bat.play[4],(unsigned)at_bat.play[6],
          (phase==WALK_COMPLETE || phase==COMPLETE || phase==FIELD_COMPLETE)?" | Complete":(phase==AIM || phase==FOUL)?" | Ready":"",detail[0]?" | ":"",detail);
 describe_bases(title,sizeof(title)," | ");
 if(at_bat.play[0x142] || at_bat.play[0x143]){
  size_t used=strlen(title);
  snprintf(title+used,sizeof(title)-used," | Score %u-%u",(unsigned)at_bat.play[0x142],(unsigned)at_bat.play[0x143]);
 }
 SetWindowTextA(window,title);
}
static void label(int x,int y,const char *s,COLORREF color){
 SetTextColor(canvas,color);
 TextOutA(canvas,x,y,s,(int)lstrlenA(s));
}
/* The practice controls share the menu's 480x320 coordinates. A swing is
   timed on press. Other clicks commit on release over the same control. */
enum Click { NONE, FIELD, LEFT_STEP, MIDDLE, RIGHT_STEP, BAT, MATCH, RUN_BACK, RUN_AUTO, RUN_FORWARD,
             RUN_FIRST, RUN_SECOND, RUN_THIRD, RUN_HOME };
static const RECT buttons[]={{310,46,352,76},{356,46,422,76},{426,46,468,76},{374,8,468,38},{374,84,468,114}};
static enum Click pressed;
/* The button and click order matches BS2RunnerControl, starting at Return. */
static const RECT runner_buttons[]={
 {12,284,156,316},{168,284,312,316},{324,284,468,316},
 {442,22,468,48},{414,8,440,34},{386,22,412,48},{414,36,440,62}
};

static int can_run(void){
 return game_mode && ready && !retry_available() && (phase==BATTED || phase==FIELDING);
}
static void send_runner_control(HWND window,int control){
 if(!can_run())return;
 if(bs2_field_runner_control(live_field,control))field_failure("runner input");
 update_title(window);
 InvalidateRect(window,NULL,FALSE);
}
static void draw_runner_controls(void){
 const char *names[]={"Return all  [A]","Auto  [S]","Advance all  [D]","1","2","3","H"};
 uint8_t occupied[]={at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot,0};
 const COLORREF amber=RGB(255,208,104),dark=RGB(18,25,33);
 SetBkMode(canvas,TRANSPARENT);
 for(int i=0;i<=RUN_HOME-RUN_BACK;++i){
  RECT r=runner_buttons[i];
  int control=i+BS2_RUN_RETURN;
  int active=bs2_field_runner_mode(live_field)==control;
  int base=control-BS2_RUN_FIRST;
  SetDCBrushColor(canvas,active?amber:base>=0?RGB(45,68,88):dark);
  FillRect(canvas,&r,(HBRUSH)GetStockObject(DC_BRUSH));
  if(base>=0 && occupied[base]){
   SetDCBrushColor(canvas,active?dark:amber);
   RECT bar={r.left+3,r.bottom-4,r.right-3,r.bottom-2};
   FillRect(canvas,&bar,(HBRUSH)GetStockObject(DC_BRUSH));
  }
  SetTextColor(canvas,active?dark:RGB(245,249,252));
  DrawTextA(canvas,names[i],-1,&r,DT_CENTER|DT_VCENTER|DT_SINGLELINE);
 }
 SetBkMode(canvas,OPAQUE);
}

static int can_aim(void){return taking && !game_mode && (phase==AIM || phase==FOUL);}

static void adjust_target(int steps){
 if(!can_aim())return;
 if(!steps)wheel_delta=0;
 aim=steps?max(-40,min(40,aim-4*steps)):0;
 replay();
}

static void draw_controls(void){
 const char *names[]={"<",taking?"Center":"Camera",">","Bat","Game"};
 for(int i=0;i<(taking?3:5);++i){
  RECT r=buttons[i];
  SetDCBrushColor(canvas,pressed==LEFT_STEP+i?RGB(61,100,128):RGB(31,54,73));
  FillRect(canvas,&r,(HBRUSH)GetStockObject(DC_BRUSH));
  SetBkMode(canvas,TRANSPARENT);
  SetTextColor(canvas,RGB(245,249,252));
  DrawTextA(canvas,names[i],-1,&r,DT_CENTER|DT_VCENTER|DT_SINGLELINE);
  SetBkMode(canvas,OPAQUE);
 }
}

static enum Click click_target(HWND window,POINT point){
 RECT client;
 GetClientRect(window,&client);
 int x,y;
 if(!menu_screen_point(client.right,client.bottom,point.x,point.y,&x,&y))return NONE;
 if(can_run()){
  for(int i=0;i<=RUN_HOME-RUN_BACK;++i)
   if(PtInRect(&runner_buttons[i],(POINT){x,y}))return (enum Click)(RUN_BACK+i);
 }
 if(!taking || can_aim()){
  for(int i=0;i<(taking?3:5);++i)
   if(PtInRect(&buttons[i],(POINT){x,y}))return (enum Click)(LEFT_STEP+i);
 }
 return FIELD;
}

static void draw_live_field(void){
 static uint32_t pixels[480*320];
 const BS2FieldSprite *commands=NULL;
 int count=bs2_field_sprites(live_field,&commands);
 const BS2TrailLine *lines=NULL;
 int line_count=bs2_field_lines(live_field,&lines);
 if(count<0 || line_count<0)return;
 bs2_field_paint(&field_art,commands,(unsigned)count,lines,(unsigned)line_count,pixels);
 BITMAPINFO info={0};
 info.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
 info.bmiHeader.biWidth=480;info.bmiHeader.biHeight=-320;
 info.bmiHeader.biPlanes=1;info.bmiHeader.biBitCount=32;
 SetDIBitsToDevice(canvas,0,0,480,320,0,0,0,320,pixels,&info,DIB_RGB_COLORS);
}
static void draw_defense_map(unsigned tick) {
 const uint8_t *commands;
 const uint8_t *map_data=is_ground?ground_data:fly_data;
 size_t map_size=is_ground?ground_size:fly_size;
 if(is_occupied_fly){map_data=occupied_fly_data;map_size=occupied_fly_size;}
 if(is_force){map_data=force_data;map_size=force_size;}
 int count;
 if(phase==WALKING || phase==WALK_COMPLETE)
  count=bs2_field_map_frame(walk_data,walk_size,walk_play.map_offset,walk_play.end_tick,tick,&commands);
 else if(is_homer)
  count=bs2_field_map_frame(homer_data,homer_size,homer.map_offset,homer.end_tick,tick,&commands);
 else count=bs2_fly_map_frame(map_data,map_size,&field,tick,&commands);
 RECT screen={0,0,480,320};
 FillRect(canvas,&screen,(HBRUSH)GetStockObject(BLACK_BRUSH));
 if(count<0)return;
 int saved=SaveDC(canvas);
 SetViewportOrgEx(canvas,120,106,NULL);
 SelectObject(canvas,GetStockObject(DC_PEN));
 for(int i=0;i<count;++i){
  BS2MapDraw op;
  memcpy(&op,commands+i*sizeof(op),sizeof(op));
  unsigned red=op.rgb565>>11,green=(op.rgb565>>5)&63,blue=op.rgb565&31;
  COLORREF color=RGB((red<<3)|(red>>2),(green<<2)|(green>>4),(blue<<3)|(blue>>2));
  SetDCPenColor(canvas,color);
  if(op.shape==0){
   MoveToEx(canvas,op.x,op.y,NULL);
   LineTo(canvas,op.width,op.height);
   SetPixelV(canvas,op.width,op.height,color);
  }else{
   SelectObject(canvas,GetStockObject(op.shape==1?DC_BRUSH:HOLLOW_BRUSH));
   SetDCBrushColor(canvas,color);
   if(op.shape==3)Rectangle(canvas,op.x,op.y,op.x+op.width,op.y+op.height);
   else Ellipse(canvas,op.x,op.y,op.x+op.width,op.y+op.height);
  }
 }
 RestoreDC(canvas,saved);
}

static void game_panel(void) {
 char text[128];
 const uint8_t *p=at_bat.play;
 const COLORREF white=RGB(241,246,250), muted=RGB(170,200,218), accent=RGB(255,208,104);
 RECT panel={8,6,472,65};
 int summary=game_break || game_final;
 if(summary)panel=(RECT){35,39,445,281};
 else if(can_run())panel.bottom=45;
 SetDCBrushColor(canvas,RGB(18,25,33));
 FillRect(canvas,&panel,(HBRUSH)GetStockObject(DC_BRUSH));
 if(can_run()){
  RECT diamond={382,45,472,65};
  FillRect(canvas,&diamond,(HBRUSH)GetStockObject(DC_BRUSH));
 }
 if(summary){
  unsigned last=p[0x12f]-(game_final?0u:1u);
  if(game_final)snprintf(text,sizeof(text),"FINAL    /    %s",p[0x142]>p[0x143]?"YOU WIN":"CPU WINS");
  else snprintf(text,sizeof(text),"END OF %u    /    CPU scored %u on %u pitches",
                last,game.home_runs,game.home_pitches);
  label(55,55,text,accent);
  label(55,89,"Inning",muted);
  label(55,111,"You",white);
  label(55,133,"CPU",white);
  unsigned start=last>9?last-8:1;
  for(unsigned i=start;i<=last;++i){
   int x=120+28*(int)(i-start);
   snprintf(text,sizeof(text),"%u",i);
   label(x,89,text,muted);
   for(unsigned side=0;side<2;++side){
    int skipped=game_final && !p[9] && i==last && side==1;
    unsigned runs=game_break && i+8==last ? previous_inning[side] : p[0x130+2*(i%9)+side];
    if(skipped)snprintf(text,sizeof(text),"X");
    else snprintf(text,sizeof(text),"%u",runs);
    label(x,111+22*(int)side,text,white);
   }
  }
  label(388,89,"R",accent);
  for(int i=0;i<2;++i){
   snprintf(text,sizeof(text),"%u",(unsigned)p[0x142+i]);
   label(388,111+22*i,text,accent);
  }
  snprintf(text,sizeof(text),"%u appearances     %u hits     %u HR     %u walks     %u K",
           game.appearances,game.hits,game.homers,game.walks,game.strikeouts);
  label(55,167,text,muted);
  if(game_final)label(55,210,"Game over",white);
  else{
   snprintf(text,sizeof(text),"Top %u     Up next    #%u  %s",(unsigned)p[0x12f],
            (unsigned)at_bat.batting_slot+1,preset==1?"Ara":"Medica");
   label(55,210,text,white);
  }
  label(55,244,game_final?"Click or Space to play again":"Click or Space to resume",accent);
  return;
 }
 snprintf(text,sizeof(text),"TOP %u       YOU %u    CPU %u       B %u    S %u    OUT %u",
          (unsigned)p[0x12f],(unsigned)p[0x142],(unsigned)p[0x143],
          (unsigned)p[5],(unsigned)p[4],(unsigned)p[6]);
 label(16,9,text,white);
 snprintf(text,sizeof(text),"#%u   %s      %s",(unsigned)at_bat.batting_slot+1,
          preset==1?"Ara":"Medica",pitch_result());
 label(16,26,text,accent);
 if(can_run())return; /* The clickable diamond replaces the passive one. */
 uint8_t slots[]={at_bat.first_base_slot,at_bat.second_base_slot,at_bat.third_base_slot};
 for(int i=0;i<3;++i){
  int x=429+18*(1-i), y=i==1?19:37;
  POINT points[]={{x,y-7},{x+7,y},{x,y+7},{x-7,y}};
  HGDIOBJ brush=SelectObject(canvas,GetStockObject(DC_BRUSH));
  SetDCBrushColor(canvas,slots[i] && p[6]<3?accent:RGB(69,92,113));
  Polygon(canvas,points,4);SelectObject(canvas,brush);
 }
 if(retry_available())label(16,44,"Unresolved play. Click or Space to retry this pitch.",RGB(255,180,120));
 else if(!ready)label(16,44,"Game data error. Press T to return to the viewer.",RGB(255,130,130));
 else if(phase==COMPLETE){
  if(runs_added)snprintf(text,sizeof(text),"%u scored     Click or Space for next batter",runs_added);
  else snprintf(text,sizeof(text),"%s",p[6]==3?"Side retired. Click or Space for score":"Click or Space for next batter");
  label(16,44,text,muted);
 }else if(phase==AIM || phase==FOUL)
  label(16,44,"Click or Space for pitch     Click or X to swing",muted);
 else if(phase==DELIVERY && swing_frame<0)label(16,44,"Click or X to swing",muted);
}

static void render(void){
 int swinging=taking && swing_frame>=0 && phase!=AIM;
 int source_y=0;
 if(swinging){
  int ace=preset==1;
  source_y=320*(bs2_swing_art_frame(ace,(GetTickCount()-swing_started)/20u)-bs2_swing_art_frame(ace,0));
 }
 HGDIOBJ old_art=SelectObject(art_dc,swinging?swings[preset-1]:fields[preset-1]);
 BitBlt(canvas,0,0,480,320,art_dc,0,source_y,SRCCOPY);
 SelectObject(art_dc,old_art);
 SetBkMode(canvas,OPAQUE);
 SetBkColor(canvas,RGB(18,25,33));
 if(ready && !taking){
  HPEN line=CreatePen(PS_SOLID,1,RGB(78,108,129));HGDIOBJ old=SelectObject(canvas,line);
  for(int i=0;i<frames;i++){
   BS2Point2 p;bs2_project_point(&p,&path[i],&camera);
   if(i==0)MoveToEx(canvas,px(p),py(p),NULL);else LineTo(canvas,px(p),py(p));
  }
  SelectObject(canvas,old);DeleteObject(line);
 }
 if(ready){
  if(taking){
   int left=min(zone.first.x,zone.second.x),right=max(zone.first.x,zone.second.x);
   int top=min(zone.first.y,zone.second.y),bottom=max(zone.first.y,zone.second.y);
   HGDIOBJ brush=SelectObject(canvas,GetStockObject(HOLLOW_BRUSH));
   HGDIOBJ pen=SelectObject(canvas,GetStockObject(DC_PEN));SetDCPenColor(canvas,RGB(149,180,168));
   Rectangle(canvas,left,top,right+1,bottom+1);SelectObject(canvas,pen);SelectObject(canvas,brush);
  }
  DWORD elapsed=(GetTickCount()-started)%(DWORD)(frames*20+1200);
  int frame=elapsed<300?0:(int)((elapsed-300)/20);if(frame>=frames)frame=frames-1;
  if(taking){
   frame=phase==DELIVERY?(int)((GetTickCount()-started)/20u):records[selected].frames-1;
   if(frame>=frames)frame=frames-1;
  }
  BS2Point2 p;
  if(taking && (phase==BATTED || phase==CONTACT || phase==FOUL || phase==FIELDING || phase==FIELD_COMPLETE)){
   p=bs2_pitch_screen_pixel(&moving_ball.position,&camera);
  }else if(taking)p=bs2_pitch_screen_pixel(&path[frame],&camera);
  else{bs2_project_point(&p,&path[frame],&camera);p=(BS2Point2){px(p),py(p)};}
  if(phase!=FIELDING && phase!=FIELD_COMPLETE && (!game_mode || phase==DELIVERY || phase==BATTED)){
   old_art=SelectObject(art_dc,ball_image);
   TransparentBlt(canvas,p.x-8,p.y-8,17,17,art_dc,0,0,17,17,RGB(255,0,255));
   SelectObject(art_dc,old_art);
  }
 }
 if(taking){
  if(game_mode){
   if(phase==FIELDING || phase==WALKING ||
      (phase==COMPLETE && !game_break && !game_final && game_result!=GAME_STRIKEOUT))draw_live_field();
   game_panel();
   if(can_run())draw_runner_controls();
   return;
  }
  if(phase==WALKING || phase==WALK_COMPLETE || phase==FIELDING || phase==FIELD_COMPLETE)draw_defense_map((GetTickCount()-field_started)/20u+1);
  char info[180];
  snprintf(info,sizeof(info),"Pitch %d   Balls %u   Strikes %u   Outs %u",pitch_number,
           (unsigned)at_bat.play[5],(unsigned)at_bat.play[4],(unsigned)at_bat.play[6]);
  size_t used=strlen(info);
  snprintf(info+used,sizeof(info)-used,"     Score %u-%u",(unsigned)at_bat.play[0x142],(unsigned)at_bat.play[0x143]);
  char runners[120]="";
  describe_bases(runners,sizeof(runners),"    ");
  if(runners[0])label(12,84,runners,RGB(235,241,246));
  label(12,8,info,RGB(235,241,246));
  snprintf(info,sizeof(info),"%s    Target offset %+d",pitch_result(),aim);
  if(phase==CONTACT && (at_bat.first_base_slot || at_bat.second_base_slot || at_bat.third_base_slot))snprintf(info,sizeof(info),"Occupied-base play unresolved");
  else if(phase==CONTACT)describe_contact(info,sizeof(info));
  label(12,28,info,RGB(255,205,105));
  if(phase==FIELDING || phase==FIELD_COMPLETE){
   unsigned tick=(GetTickCount()-field_started)/20u+1;
   if(is_homer){
    static const char *legs[]={"Running to first.","Rounding first.","Rounding second.","Rounding third.","Crossing home plate."};
    if(homer_state.score_tick)snprintf(info,sizeof(info),"%s.",homer_name[homer.occupied]);
    else if(homer_state.scored){
     unsigned runs=0;
     for(unsigned i=1;i<=homer.occupied;++i)runs+=(homer_state.scored>>i)&1u;
     snprintf(info,sizeof(info),"%u %s scored. %s",runs,runs==1?"run":"runs",legs[homer_state.bases[0]]);
    }else snprintf(info,sizeof(info),"%s",legs[homer_state.bases[0]]);
   }else if(is_force){
    const char *action="Pitcher tracking the ground ball.";
    if(force_defense.possessions==1){
     action=force_play.second_tick?"Pitcher throws to second.":"Pitcher throws to first.";
     if(tick<force_play.throw_tick)action="Pitcher fields the grounder.";
    }
    if(force_defense.possessions==2){
     action=tick<force_play.relay_tick?"Runner forced out at second.":"Second baseman throws to first.";
     if(!force_play.second_tick)action="Out at first. Side retired.";
    }
    if(force_defense.possessions==3)action="Out at first. Double play.";
    snprintf(info,sizeof(info),"%s",action);
   }else if(is_ground){
    if(contact_pattern>=BS2_SINGLE && at_bat.first_base_slot)
     snprintf(info,sizeof(info),"Safe at first. %s",ground_defense.received_tick?"Throw received.":"Ball in play.");
    else if(ground_defense.received_tick)snprintf(info,sizeof(info),"%s",
      at_bat.first_base_slot?"The runner beat the throw to first.":"First baseman received the throw. Out at first.");
    else if(contact_pattern>=BS2_SINGLE)snprintf(info,sizeof(info),"%s",
         tick>=ground.throw_tick?"Throw in progress.":ground_defense.pickup_tick?"Ball fielded.":"Fielders tracking the ball.");
    else if(tick>=ground.throw_tick)snprintf(info,sizeof(info),"%s throws to first.",fielders[field.fielder]);
    else snprintf(info,sizeof(info),"%s %s the ground ball.",fielders[field.fielder],
      ground_defense.pickup_tick?"fielded":"tracking");
   }else if(is_occupied_fly && occupied_fly.score_tick && tick>=occupied_fly.score_tick)
    snprintf(info,sizeof(info),"Sacrifice fly. Runner scores from third.");
   else if(is_occupied_fly && field.out_tick<field.catch_tick && tick>=field.out_tick)
    snprintf(info,sizeof(info),"Infield fly. Batter out. %s%s",fielders[field.fielder],
             tick>=field.catch_tick?" caught the ball.":" tracking the ball.");
   else snprintf(info,sizeof(info),"%s%s",fielders[field.fielder],tick>=field.catch_tick?" caught the fly ball.":" tracking the ball.");
   label(12,48,info,RGB(212,223,233));
   if(phase==FIELD_COMPLETE)label(12,66,at_bat.play[6]==3?"Side retired. Space / click: restart":"Space / click: next batter",RGB(235,241,246));
  }else if(phase==WALKING || phase==WALK_COMPLETE){
   label(12,48,phase==WALK_COMPLETE?"Space / click: next batter":"Ball four. Runners advancing.",RGB(212,223,233));
  }else if(phase==AIM && advanced_lineup){
   snprintf(info,sizeof(info),"Batting %u: %s    Space / click: pitch",(unsigned)at_bat.batting_slot+1,preset==1?"Ara":"Medica");
   label(12,48,info,RGB(212,223,233));
  }else if(phase==COMPLETE){
   if(last_call==5 && at_bat.play[6]==3)
    snprintf(info,sizeof(info),"Side retired. Space / click: restart");
   else snprintf(info,sizeof(info),"Space / click: next batter (slot %u)",(unsigned)at_bat.reserved_slot+1);
   label(12,48,info,RGB(212,223,233));
  }else if(phase==BATTED)label(12,48,"Ball in play",RGB(212,223,233));
  else if(phase==CONTACT)label(12,48,"Contact. Space / click: new at-bat",RGB(212,223,233));
  else if(phase==FOUL)label(12,48,"Foul ball. Space / click: next pitch",RGB(212,223,233));
  else if(phase==DELIVERY)label(12,48,swing_frame<0?"Click or X to swing":"Swing",RGB(255,205,105));
  else if(phase==AIM)label(12,48,"Space / click: pitch    X / click: swing",RGB(212,223,233));
  if(can_aim()){
   label(12,66,"Aim: A/D, arrows or wheel    T: pitch viewer",RGB(212,223,233));
   draw_controls();
  }else if(phase!=FIELD_COMPLETE)label(12,66,"T: pitch viewer    Esc: exit",RGB(212,223,233));
  if(!ready)label(12,100,"Could not generate or judge this pitch.",RGB(255,130,130));
  return;
 }
 label(12,8,"BASEBALL SUPERSTARS II - PITCH MOTION",RGB(235,241,246));
 char info[180];snprintf(info,sizeof(info),"Curve %d/%u   Group %d / variant %d   Camera %d",selected+1,(unsigned)(sizeof(records)/sizeof(records[0])),records[selected].group,records[selected].variant,preset);
 label(12,29,info,RGB(160,187,204));
 label(12,48,"Left / Right: curve    Up / Down: camera",RGB(212,223,233));
 label(12,66,"Space / click: replay    T: bat    Esc: exit",RGB(212,223,233));
 draw_controls();
 if(!ready)label(12,100,"This curve could not be generated.",RGB(255,130,130));
}
static void paint_window(HWND window,HDC dc){
 RECT r;
 GetClientRect(window,&r);
 FillRect(dc,&r,(HBRUSH)GetStockObject(BLACK_BRUSH));
 render();
 Rect view=menu_viewport(r.right,r.bottom);
 if(view.w>0&&view.h>0){
  SetStretchBltMode(dc,COLORONCOLOR);
  StretchBlt(dc,view.x,view.y,view.w,view.h,canvas,0,0,480,320,SRCCOPY);
 }
}
static HBITMAP load_art(HINSTANCE instance,int id){
 return (HBITMAP)LoadImageA(instance,MAKEINTRESOURCEA(id),IMAGE_BITMAP,0,0,LR_CREATEDIBSECTION);
}
static LRESULT CALLBACK proc(HWND window,UINT message,WPARAM w,LPARAM l){
 switch(message){
 case WM_CREATE:{
  HDC dc=GetDC(window);canvas=CreateCompatibleDC(dc);bitmap=CreateCompatibleBitmap(dc,480,320);ReleaseDC(window,dc);
  HINSTANCE instance=((LPCREATESTRUCTA)l)->hInstance;
  HRSRC raw=FindResourceA(instance,MAKEINTRESOURCEA(106),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  flight_data=(const unsigned char *)LockResource(LoadResource(instance,raw));
  flight_size=SizeofResource(instance,raw);
  if(!flight_data || !flight_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(107),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  fly_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  fly_size=SizeofResource(instance,raw);
  if(!fly_data || !fly_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(108),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  ground_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  ground_size=SizeofResource(instance,raw);
  if(!ground_data || !ground_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(109),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  force_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  force_size=SizeofResource(instance,raw);
  if(!force_data || !force_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(110),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  walk_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  walk_size=SizeofResource(instance,raw);
  if(!walk_data || !walk_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(111),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  homer_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  homer_size=SizeofResource(instance,raw);
  if(!homer_data || !homer_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(112),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  occupied_fly_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  occupied_fly_size=SizeofResource(instance,raw);
  if(!occupied_fly_data || !occupied_fly_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(113),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  match_data=(const uint8_t *)LockResource(LoadResource(instance,raw));
  match_size=SizeofResource(instance,raw);
  if(!match_data || !match_size)return -1;
  raw=FindResourceA(instance,MAKEINTRESOURCEA(114),MAKEINTRESOURCEA(10));
  if(!raw)return -1;
  field_image=LockResource(LoadResource(instance,raw));field_image_size=SizeofResource(instance,raw);
  raw=FindResourceA(instance,MAKEINTRESOURCEA(115),MAKEINTRESOURCEA(10));
  if(!raw || bs2_field_art_open(&field_art,LockResource(LoadResource(instance,raw)),SizeofResource(instance,raw)))return -1;
  if(game_mode)reset_appearance();
  art_dc=CreateCompatibleDC(canvas);
  fields[0]=load_art(instance,FIELD_RIGHT);
  fields[1]=load_art(instance,FIELD_LEFT);
  swings[0]=load_art(instance,SWING_RIGHT);
  swings[1]=load_art(instance,SWING_LEFT);
  ball_image=load_art(instance,PITCH_BALL);
  if(!canvas||!bitmap||!art_dc||!fields[0]||!fields[1]||!swings[0]||!swings[1]||!ball_image)return -1;
  previous_bitmap=(HBITMAP)SelectObject(canvas,bitmap);
  font=CreateFontA(-13,0,0,0,FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,DEFAULT_QUALITY,DEFAULT_PITCH,"Segoe UI");
  if(font)previous_font=(HFONT)SelectObject(canvas,font);
  replay();update_title(window);SetTimer(window,1,20,NULL);return 0;
 }
 case WM_TIMER:
  if(taking){
   enum PitchPhase previous=phase;
   unsigned outs=at_bat.play[6], first=at_bat.first_base_slot, second=at_bat.second_base_slot;
   unsigned third=at_bat.third_base_slot, runs=at_bat.play[0x142], call=at_bat.play[11];
   update_appearance();
   if(previous!=phase || call!=at_bat.play[11] || outs!=at_bat.play[6] || first!=at_bat.first_base_slot ||
      second!=at_bat.second_base_slot || third!=at_bat.third_base_slot || runs!=at_bat.play[0x142])update_title(window);
  }
  InvalidateRect(window,NULL,FALSE);return 0;
 case WM_ERASEBKGND:return 1;
 case WM_KEYDOWN:
  if(l&((LPARAM)1<<30))return 0;
  if(w==VK_ESCAPE){DestroyWindow(window);return 0;}
  if((w=='T' || w==VK_SPACE) && GetCapture()==window)ReleaseCapture();
  if(w=='G' && !taking){
   taking=game_mode=1;reset_appearance();replay();update_title(window);InvalidateRect(window,NULL,FALSE);return 0;
  }
  if(w=='T'){
   game_mode=0;
   wheel_delta=0;
   taking=!taking;reset_appearance();replay();update_title(window);InvalidateRect(window,NULL,FALSE);return 0;
  }
  if(w=='A')w=VK_LEFT;
  if(w=='D')w=VK_RIGHT;
  if(can_run() && ((w>='1' && w<='4') || w=='H')){
   send_runner_control(window,w=='H'?BS2_RUN_HOME:BS2_RUN_FIRST+(int)w-'1');
   return 0;
  }
  if(can_run() && (w==VK_LEFT || w==VK_RIGHT || w=='S' || w==VK_DOWN)){
   send_runner_control(window,w==VK_LEFT?BS2_RUN_RETURN:w==VK_RIGHT?BS2_RUN_ADVANCE:BS2_RUN_AUTO);
   return 0;
  }
  if(taking){
   if(w==VK_SPACE)take_or_restart();
   else if(w=='X')swing();
   else if(w==VK_LEFT || w==VK_RIGHT)adjust_target(w==VK_LEFT?-1:1);
   else if(w==VK_HOME)adjust_target(0);
   update_title(window);InvalidateRect(window,NULL,FALSE);return 0;
  }
  if(w==VK_LEFT)selected=(selected+368)%369;
  else if(w==VK_RIGHT)selected=(selected+1)%369;
  else if(w==VK_UP||w==VK_DOWN)preset=3-preset;
  else if(w!=VK_SPACE)return DefWindowProcA(window,message,w,l);
  replay();InvalidateRect(window,NULL,FALSE);return 0;
 case WM_MOUSEWHEEL:{
  POINT pt={(short)LOWORD(l),(short)HIWORD(l)};
  if(!can_aim() || !ScreenToClient(window,&pt) || click_target(window,pt)==NONE)return 0;
  wheel_delta+=GET_WHEEL_DELTA_WPARAM(w);
  int steps=wheel_delta/WHEEL_DELTA;
  wheel_delta%=WHEEL_DELTA;
  if(steps)adjust_target(steps);
  InvalidateRect(window,NULL,FALSE);return 0;
 }
 case WM_LBUTTONDOWN:{
  enum Click hit=click_target(window,(POINT){(short)LOWORD(l),(short)HIWORD(l)});
  if(!hit)return 0;
  if(hit>=RUN_BACK){send_runner_control(window,(int)hit-RUN_AUTO);return 0;}
  if(taking && phase==DELIVERY){swing();return 0;}
  if(taking && !retry_available() && phase!=AIM && phase!=FOUL && phase!=COMPLETE && phase!=CONTACT &&
     phase!=FIELD_COMPLETE && phase!=WALK_COMPLETE)return 0;
  pressed=hit;SetCapture(window);InvalidateRect(window,NULL,FALSE);return 0;
 }
 case WM_KILLFOCUS:
 case WM_CANCELMODE:
  wheel_delta=0;
  if(GetCapture()==window)ReleaseCapture();
  return DefWindowProcA(window,message,w,l);
 case WM_CAPTURECHANGED:
  pressed=NONE;InvalidateRect(window,NULL,FALSE);return 0;
 case WM_LBUTTONUP:{
  enum Click hit=pressed;
  if(hit==NONE)return 0;
  pressed=NONE;ReleaseCapture();
  if(hit!=click_target(window,(POINT){(short)LOWORD(l),(short)HIWORD(l)}))return 0;
  if(hit==FIELD){
   if(taking){take_or_restart();update_title(window);}else replay();
  }else if(taking){
   if(can_aim())adjust_target((int)hit-MIDDLE);
  }else{
   WPARAM key=hit==MATCH?'G':hit==BAT?'T':hit==MIDDLE?VK_UP:hit==LEFT_STEP?VK_LEFT:VK_RIGHT;
   SendMessageA(window,WM_KEYDOWN,key,0);
  }
  InvalidateRect(window,NULL,FALSE);return 0;
 }
 case WM_PAINT:{
  PAINTSTRUCT paint;HDC dc=BeginPaint(window,&paint);
  paint_window(window,dc);EndPaint(window,&paint);return 0;
 }
 case WM_PRINTCLIENT:paint_window(window,(HDC)w);return 0;
 case WM_DESTROY:
  bs2_field_close(before_pitch.field);before_pitch.field=NULL;
  bs2_field_close(live_field);live_field=NULL;
  if(art_dc)DeleteDC(art_dc);
  if(fields[0])DeleteObject(fields[0]);
  if(fields[1])DeleteObject(fields[1]);
  if(swings[0])DeleteObject(swings[0]);
  if(swings[1])DeleteObject(swings[1]);
  if(ball_image)DeleteObject(ball_image);
  KillTimer(window,1);
  if(font){SelectObject(canvas,previous_font);DeleteObject(font);}
  if(bitmap){SelectObject(canvas,previous_bitmap);DeleteObject(bitmap);}
  if(canvas)DeleteDC(canvas);PostQuitMessage(0);return 0;
 }
 return DefWindowProcA(window,message,w,l);
}
int WINAPI WinMain(HINSTANCE instance,HINSTANCE previous,LPSTR args,int show){
 (void)previous;
 game_mode=strcmp(args,"--game")==0 || strncmp(args,"--game --seed ",14)==0;
 taking=game_mode || strcmp(args,"--at-bat")==0;
 fixed_practice_seed=strcmp(args,"--fixed-seed")==0;
 if(strncmp(args,"--at-bat --seed ",16)==0 || strncmp(args,"--game --seed ",14)==0){
  const char *number=args+(game_mode?14:16);
  char *end;
  unsigned long value=strtoul(number,&end,10);
  if(end==number || *end!='\0')return 2;
  taking=1;fixed_practice_seed=1;practice_seed=(uint32_t)value;
 }
 reset_appearance();SetProcessDPIAware();
 WNDCLASSA wc={0};wc.lpfnWndProc=proc;wc.hInstance=instance;wc.lpszClassName="BS2PitchMotion";wc.hCursor=LoadCursor(NULL,IDC_ARROW);
 if(!RegisterClassA(&wc))return 1;
 HWND window=CreateWindowExA(0,wc.lpszClassName,"BS2 Pitch Motion",WS_OVERLAPPEDWINDOW,CW_USEDEFAULT,CW_USEDEFAULT,980,700,NULL,NULL,instance,NULL);
 if(!window)return 1;ShowWindow(window,show);UpdateWindow(window);
 MSG message;int result;while((result=GetMessageA(&message,NULL,0,0))>0){TranslateMessage(&message);DispatchMessageA(&message);}
 return result<0?1:(int)message.wParam;
}
