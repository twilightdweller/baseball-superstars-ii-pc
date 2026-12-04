# Checkpoint 25. Three-run home runs and grand slams

Start a fresh practice session with `--at-bat --seed 169` for two walks or `--at-bat --seed 7` for three. For each walk, move the target right six times, take four pitches and advance with Space. Leave the target centered for the next batter. Start the pitch and press X about 0.30 seconds later.

## Original defense

The extractor keeps the original runner manager alive from the first walk through the next swing. It captures the destinations and speeds from the movement routine at `0xcf264`. The HR04 resource holds 24 records covering three directions, both batters and zero through three runners. Each record has room for ten legs, four for the batter, three from first, two from second and one from third.

| Setup | Batter | Run credits by defense tick | Display interval | Defense exit |
| --- | --- | --- | ---: | ---: |
| Two walks | Ara | 50, 85, 119 | 13 | 172 |
| Two walks | Medica | 52, 82, 123 | 13 | 176 |
| Three walks | Ara | 25, 50, 85, 139 | 10 | 190 |
| Three walks | Medica | 24, 52, 82, 139 | 10 | 190 |

The batter's movement speed is 12 for both grand slams. With two runners, Ara uses 14 and Medica uses 13. Each runner scores on the update after reaching home. The original can temporarily report two runners at the same base. With Medica batting and the bases loaded, the runner from second reaches third on tick 20, but the runner who started on third still holds that base until tick 23. Windows moves both and gives the leading player priority when reporting occupancy.

The native code uses a separate lineup slot, position and current base for every runner. A bit per player prevents duplicate scoring on repeated updates. The last run starts the score display. As in checkpoint 22, the test supplies the Android celebration-complete signal and Windows uses the minimap and score display.

## Verification and boundaries

The 18 three-run plays cover 3,132 frames. The 18 grand slams cover 3,420. Each comparison checks the original positions, base occupants, calls, inning and team totals, minimap commands, outs, batter reservation and next pitch. Both starting batting orders and zero through two outs are covered. Windows keyboard tests check each score change and the next called strike.

These new plays require two or three consecutive walks from empty bases, alternating player types and the first shuffled home-run variant in its direction. A fourth walk, other ways of putting two or three runners aboard and repeated player types across the ninth slot remain outside this comparison. The next target is a fly ball with a runner on first.
