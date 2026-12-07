# Checkpoint 27 | Catches with runners aboard and single patterns

## Occupied fly balls

The extractor follows one to three consecutive walks or Ara's first group 4 single on the same ARM machine. It uses the original pitch setup, starts defense at 0xad114 and steps 0xad5b4 until defense ends. The comparison changes the starting count from 0-0 to one strike and two balls. Each frame checks the call, catch flag, out flag, outs, runner identities, score and minimap commands. The next batter takes a centered pitch unless the catch retires the side.

The four supported fly variants produce 84 cases across 4,752 frames. They include 16 outs called before the catch and two sacrifice flies. With two outs, runners can leave their bases before the catch. With fewer than two outs the 56 next pitches retain the surviving runners.

On the second shuffled group 1 fly with the bases loaded and Medica batting, the outfielder catches the ball on update 36. The runner leaves third on 65 and scores on 66. The defense ends on 89. The runner manager compacts the two remaining objects. Windows keeps their original lineup slots. The corresponding Ara play holds all three runners.

Resource 112 contains the existing field descriptor followed by the starting occupancy, route to first, number of base changes and score tick. Four-byte changes before each minimap stream identify the update and relative occupants of first, second and third. C applies each change once even if the renderer skips updates. Fielder decisions, tag-up timing and base changes for these flies still come from the APK at build time.

## Single patterns

An empty-base swing selecting groups 15 through 17 now plays through the first three shuffled variants in each direction. The 54 comparisons include both batters and all three starting out counts. The original defense yields 30 safe arrivals, 12 outs on throws and 12 catches. Groups 15 and 17 at order 1 are caught before the bounce. All other cases use the existing native collision and runner code.

The extractor observes possession at 0xa5ab0, throws at 0xb9408 and batter-runner strides at 0xcf264. Group 15 order 0 includes repeated recoveries by the second baseman before a throw to first. Order 2 includes a relay. Collision stage 2 checks intermediate contacts. Disabling a required contact prevents the play from finishing. The final receiver can be another infielder when the runner is already safe.

The build still generates fielding decisions and minimap commands from the original. Later variants, doubles and most occupied-base hits remain unresolved. The next target is a single with a runner on first, including throw choice and the lead runner's destination.
