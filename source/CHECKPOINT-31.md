# Checkpoint 31. Live batting flight, runner state and ball trails

## Game mode

Game mode passes the current bb_rand state at 0x2fd35c to the translated batting launch at 0xaa910, through BeginDefense and Run, then back to the next pitch. The batting ball has a separate CCLGame buffer because the test setup also needs a live CBBGGameRun. Pattern indices still follow the extracted shuffle order. Practice and the original differential tests retain their recorded seeds.

The field adapter now synchronizes runner AI and the runner manager at the pitch boundary using calls from 0x17acc2 and 0x173074. It restores the defense after inning changes using the sequence at 0x178aec. These calls cover the field portion of the transition. CPU half-innings still use the simulation recordings.

The renderer runs PlayBallTailParticle and PlayBallTailLine each update. The translated clipping routine at 0x7ca90 feeds the Windows fixed-point line renderer. Trails appear above the field tiles and behind the players. The comparison uses the APK's LineDDAFixedPoint at 0x7df64. Other particles, defender alerts, celebrations, judge graphics and exact camera timing remain open.

## Verification

- All 1,232 launch variants matched 51,442 cached batting positions at the original seeds. The separate recorded-seed defense sweep finished in 82,099 ticks.
- The live comparison matched 843 updates and 221,255 stadium and sprite commands. The two new sequences compare the batting path and random state through a catch with first occupied and a forced walk.
- Three plays matched 259 trail segments, 73,506 original ARM blits and 40,550,400 RGB pixels across 264 frames. The pixel comparison shares the scene commands and excludes the Windows overlay.
- The Windows mouse test finished 4-3 in 14 innings after 186 actions and restarted.
- A local accelerated timing harness finished 16 games. Game 14 required two retries on the same sixth-inning contact. The harness checked restoration of the batting state, pitch number, pattern cursors and seed. Taking the pitch allowed play to continue.

## Unresolved cases

The original ARM routines and Windows both put two active runners on first in the recorded-seed setup after group 4 order 0 followed by group 15 order 4. A miss triggers AtCatchMiss at 0x173a4c. GetRunnerByBase returns only the first match. An earlier five-play sequence also stalled on group 15 order 4 with runners on second and third. Matching the isolated ARM setup does not establish how a complete Android match handles these events.

With seed 12, group 4 order 0 followed by group 15 order 4 produces an out. A subsequent walk fails to finish within 600 updates in both implementations. Reproduce it after building with the following command.

```powershell
python source/test_live_field.py baseball-superstars-ii.apk build/bs2-live-field.dll build --walk-after-fly
```

The optional case currently raises `AssertionError: ('Play never ended', -1, 0)`. Trace runner return and forced movement between the catch and ball four before changing the outcome logic.

The Windows retry control restores a copy of the field and pre-pitch state on request after an error or 600 field updates. A long play keeps running until the player chooses to retry. No result is awarded by the retry. Repeating the same input can reproduce the problem.
