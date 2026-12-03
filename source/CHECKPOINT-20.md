# Checkpoint 20. Ball four and runner advancement

With seed 1184, swing immediately on the first pitch to reach first as Ara. Press Space to bring up Medica, tap Right six times, then take four pitches. Space after the walk brings up the third batter with Medica on first and Ara on second. The target returns to center. The next pitch is a called strike if taken.

## Original behavior

The pitch judge at `0x169f2c` reserves the next batter on ball four. After 31 judge ticks, the ordinary flow manager at `0xcbfe8` selects state 24. The build runs `BeginDefense` at `0xad114` and steps the original defense at `0xad5b4` until it returns state 14. It captures the initial position, bag and speed at `MoveNext` and the original minimap draws for the six combinations of batter and runner on first.

The Windows game moves each runner with the recovered integer movement rule. A runner occupies the next base on arrival. After Ara's single, the runner manager reports Ara on second at tick 29 and Medica on first at tick 31. Defense finishes at tick 46. In the reverse matchup both arrive on tick 30 and defense ends on tick 45. The viewer uses one-based lineup slots to retain runner identity when two slots use the same practice batter.

## Verification

The comparison covers 21 walks and 957 defensive frames. It compares positions, occupancy, minimap commands, count, outs, a 3–2 score, the reserved slot and the next pitch after both runners reach base. It covers all starting out counts, slot nine wrapping to slot one and repeated or skipped display updates. Windows input tests exercise an opening walk and a single followed by a walk.

## Scoring reference

A separate ARM test takes four consecutive walks with Ara leading off. The third walk loads the bases. On the fourth, the first run appears on tick 31. Defense ends on tick 50 with all three bases occupied. The fifth batter takes a strike with the score still 1–0. The native game currently ends the practice sequence when ball four would force a runner from second to third. Third base, scoring and the runner manager's reordering of runners after a run are the next steps.
