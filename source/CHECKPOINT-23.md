# Checkpoint 23. A single followed by a two-run home run

Run `build\BS2-Pitch-Motion.exe --at-bat --seed 6676` in a fresh process. Leave the target centered. Press Space and immediately press X. After Ara reaches first, press Space for Medica. Press Space again and swing with X about 0.30 seconds later. After the play ends, press Space for the third batter and take a centered pitch.

## Original sequence

The swing comparison carries the original random state from the first swing to the next. With seed 6676, an opening swing at tick 0 or 1 gives group 4. With a runner on first, Medica's swing at tick 14, 15 or 16 gives group 22.

The extractor keeps the original runner manager alive between the single and the home run. Ara leads off first at stadium coordinates (-159, 0, -1230). Starting from the bag would change when she scores. The HR02 resource stores four legs for the batter and three for the lead runner, along with the original minimap commands. The Windows build advances each runner with the recovered integer movement routine.

| Runner | First | Second | Third | Home | Run credited |
| --- | ---: | ---: | ---: | ---: | ---: |
| Ara | Already on | 22 | 51 | 81 | 82 |
| Medica | 31 | 61 | 91 | 122 | 123 |

The score goes from 0-0 to 1-0 to 2-0. The score display starts when Medica scores. The APK sets game offsets `0x388` and `0x38c` to 40 and 2. With the same celebration-complete input as checkpoint 22, defense exits on tick 184. The next batter takes a called strike with the bases empty and the original out count.

## Verification and limits

Nine two-run plays cover groups 21 through 23 with zero, one and two outs. Across 1,656 defense frames the test compares both positions, lineup slots on each base, team and inning runs, outs, call, batter reservation and minimap commands. It checks repeated and skipped updates and the next pitch. The Windows keyboard test also checks both score changes.

The occupied-base path only accepts Medica immediately following Ara's first shuffled group 4 single and the first shuffled home run of each direction. The viewer leaves other combinations unresolved. Walks, other singles and other batter orders need their own comparisons before this path can cover them. The next case is a walk followed by a two-run home run.
