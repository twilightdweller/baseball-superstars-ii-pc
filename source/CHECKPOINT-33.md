# Checkpoint 33. Base selection and defender alerts

## Playing

After contact, click a destination on the diamond or press 1, 2, 3 or H. The 4 key also targets home. A gold underline marks an occupied base. Return all, Auto and Advance all still use A, S and D. Each play starts on Auto.

## Runner decisions

The original OnRunnerAI code at `0x9b62e` reads keypad keys 6, 2, 4 and 8 for first, second, third and home. The Windows controls send those keys through the defense input handlers. The APK decides which runners respond.

Windows queues the latest command while two active runners report the same base or a runner is returning after a drop. Auto cancels the queue. A new dropped catch switches the controller back to Auto. If the original AI pauses at a base waiting for a decision, Windows confirms a latched advance with the corresponding base key or resumes Auto. The timing of these handoffs is a Windows adaptation. The comparison tests send the equivalent key schedule to the original routines independently.

The field compiler now includes both indirect square-root callbacks at `0x801fc` and `0x80204`. A throw to second reached them through function pointers that the direct branch scan missed.

## Third outs

In two force plays with second and third occupied, the APK ends the inning with two runner records pointing at third. A lookup by base returns only one. The tests compare every active record in order on every update and require the exact ending in these two cases. After each play, the test reuses the field object for a new inning and verifies a leadoff walk leaves only the batter on first. The full-game test checks the actual inning transitions separately.

## Animation

The field now calls DrawDefenderExclamationMark at `0xaf71c` after the main sprite pass. The player effect uses animation zero from the supplied APK. The keyframe decoder reads the delay before the signed offsets. A reference play checks the two alternating frames, positions and three-pixel offset over five updates.

## Verification

| Check | Result |
| --- | --- |
| Missed catch with a runner on first | All six commands at each of 50 input times finished with both runners accounted for. |
| Two inning-ending force plays | Each matched 189 ARM updates. Both next-inning walks passed. |
| Accelerated Windows games | 25 games, 917 runner commands, 227 inning changes, 757 checks of runners, runs and outs before the third out. No retries. |
| Field compositing | 301 frames across four plays, 364 trail segments and 46,233,600 pixels matched the reference using the same draw commands. The Windows controls are tested separately. |
| Windows input | The mouse and keyboard selected all destinations. A mouse-only game finished nine innings and restarted. |

Use `python verify_windows.py --rebuild-game` after a full build to recompile the field, rebuild the artwork and game, and test the controls using cached plays. Use `python verify_windows.py --runner-games` to repeat the accelerated games. Run the full build again after changing the APK or the cached play extractors.

The fixed matchup, recorded CPU half-innings and Windows interface remain. Original touch gestures, full scoring attribution, additional effects, celebrations and the exact camera transition still need verification.
