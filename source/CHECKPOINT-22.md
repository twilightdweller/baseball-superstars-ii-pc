# Checkpoint 22. Solo home runs

Start `build\BS2-Pitch-Motion.exe --at-bat --seed 7` with the target centered. Press Space, then X about 0.30 seconds later. After the ball flight, the minimap follows Ara around the diamond. The score becomes 1-0. When the play finishes, press Space for Medica, then Space again to take a pitch.

## What the APK does

`CBBGGameRun::IsHomerun` at `0x164264` recognizes groups 21 through 23. The extractor starts the first shuffled flight of each group for each practice batter. It runs the defense loop at `0xad5b4`, observes movement at `0xcf264` and captures the minimap drawing commands. Play byte `0x0b` changes to 6 on defense tick 23, 27 or 31 depending on the group. The run comes later.

| Batter | First | Second | Third | Home | Run posted | Defense ends |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ara | 30 | 59 | 88 | 118 | 119 | 160 |
| Medica | 31 | 61 | 91 | 122 | 123 | 164 |

Ticks start at one when defense starts. Windows shows the batted-ball flight before the defensive minimap. The table measures the defense loop alone. The native runner uses the existing integer movement routine and each leg's destination and speed. The last base reached stays occupied until the next arrival. Home clears the bases. On the next update the first-inning run count and team total each increase by one.

The original waits for a presentation signal and a score display. The verification harness supplies the celebration-complete byte at game offset `0x1241` when the batter scores and invokes `DrawDefenseScore` at `0x16bc54` every tick. It skips bitmap lookup and team logo drawing. With that input the original takes two 20-tick intervals and one more update to exit. Windows shows the score and minimap in place of the Android celebration. The timing above applies to that presentation choice.

## Verification and limits

The six HR01 records contain the four legs, call and display timing, end tick and minimap offset. The native code checks route continuity and the expected finish before crediting a run. The comparison exercises all three out counts, a full count, a nonzero starting score and lineup wrap. It checks 2,916 frames across 18 plays, skipped and repeated updates, batter reservation and the following pitch. The keyboard test drives the ordinary swing and next-batter controls.

Only the first shuffled variant per direction with empty bases is supported. Later variants and occupied-base home runs remain unresolved in Windows. The build still extracts the flight and minimap from the APK.

## Next acceptance case

The ARM-only test starts with Ara's group 4 single and Medica's group 22 home run. Ara reaches home on tick 81 and scores on 82. Medica reaches home on 122 and scores on 123. The original starts its display with 40 ticks and two runs, then releases the next batter on tick 184. The third batter takes a strike with empty bases, unchanged outs and a 2-0 lead. The native port still needs to move both runners through that sequence.
