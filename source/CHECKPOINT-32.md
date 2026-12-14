# Checkpoint 32. Runner control and consecutive plays

## What changed

Game mode previously assigned the offense to a human during fielding without providing runner controls. Windows now starts each field play with the original computer controller on offense. Batting stays under player control. A manual command hands the runners to the user until Auto is selected or the play ends. The controls are Windows additions. The command handlers and running decisions come from the APK.

CBBGGameRun::IsUserAttack at 0x163d98 reads the batting side's controller. CCLDefenseMain receives Return (-16) and Advance (48) through OnKeyPressed and OnKeyReleased at 0xab170 and 0xab174. Runner PreUpdate checks those codes at 0x9ca44. A press lasts one field update. The most recent request before the update wins.

A throw left the field ball in throw mode. ExpectBallState at 0x97614 then returned early on a walk, leaving the previous fly-out state active. The runner reached second and shuttled between third and home. On a walk following a throw, the Windows adapter now initializes the dead ball with the original constructor at 0xb9728. The exact Android transition between those plays remains unverified. The runner manager still chooses the destinations.

Pitch selection now uses ResetSession at 0xd7f64, called from ResetMotion at 0x16a808. The Windows bridge also copies the current call to the game result word that EndOfDefense checks before reserving the next batter. The reference test sends the called ball through the original event dispatcher with event 0xbba.

## Regression cases

| Sequence | Verified outcome |
| --- | --- |
| Single, missed catch with first occupied, recorded seeds | On Auto, the lead runner is out and the batter takes first. The unassisted manual setup had put both on first. |
| Single, fly out, walk with seed 12 | The walk finishes in 45 updates. Slots 3 and 1 occupy first and second. |
| Two fouls, called ball, single in slot 2 | Slot 3 is reserved for the next appearance. The previous build retained the foul verdict. |

The recorded-seed tests also send Advance, Return and Auto during live play and compare each update with the ARM routines. An offscreen Windows test checks the mouse and keyboard controls and their selected state. Run it with `python source/test_at_bat_viewer.py build/BS2-Pitch-Motion.exe --runner-controls`.

With `--walk-after-fly`, the live comparison matched 1,570 updates and 412,044 stadium and sprite commands. The field raster test still matched 40,550,400 pixels across 264 frames using the same scene commands. The Windows control overlay is checked separately.

The local accelerated harness completed 16 games with varied swing timing without a retry. The mouse-only test completed nine innings in 144 actions, finished 7-2 and restarted. These runs cover the fixed matchup. Manual choices can still produce conflicting base occupants, so the retry control remains available. Exact Android touch layout, transition timing, additional animation effects and full scoring attribution remain open.
