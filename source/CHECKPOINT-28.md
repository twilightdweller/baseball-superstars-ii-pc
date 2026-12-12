# Checkpoint 28 | A complete game as the batter

Launch `Play-Batter-Game.cmd`, choose **Game** in the pitch browser or run `build/BS2-Pitch-Motion.exe --game`. A seed such as `--game --seed 12` fixes both random streams. Swing timing still depends on the input. The player bats for the visiting team with nine slots occupied by Ara and Medica. The first slot bats again after the ninth.

## Pitches and plays

Normal-difficulty pitches use the 72 rows in `pitchpattern_normal.arr`. Native C implements the original count and occupancy lookup, pitch result selection and aim from `CPitchPattern` and `CBBGGameRun::SetAIPitchPos`. The same fastball curve is used throughout. The game recognizes pickoff requests and skips the throw. A decision to pitch with the bases loaded uses the original pitch location.

The existing swing, strike zone, pitch judgment and ball movement drive the batter view. Game mode selects a recovered fielding play when the group, variant, lineup, runners and outs match its supported state. Those plays show the original defensive map. Walks with a contiguous group of forced runners use the original routes. With a gap, runners beyond the first open bag hold. Scoring plays now update the current inning using `IncInnScore`.

For other contacts, the native port enters the original `CSimulation::Batting` result dispatch with the live swing pattern. It preserves the speed check on a grounder, the extra-base roll on hits, the two-strike foul limit and the original sacrifice rules. These auto-play outcomes can differ from the on-field defense for the same ball. In particular, the auto-play fly branch at 0xec28e can remove the runner from third without calling `IncInnScore`. The comparison checks that behavior directly.

## Opposing turns and the final score

Resource 113 contains the pitch table, the two running abilities and scoring events from 2,016 home half-innings run through the APK during the build. Each of the nine starting slots has 64 regulation samples and 16 samples for each extra inning from 10 through 19. The extra-inning batting adjustment reaches its cap by the nineteenth inning. The opponent uses the fixed matchup under the ordinary simulation rules, with statistics consumers disabled. Turn selection uses a separate seeded stream. Each event stores runs, outs and the next lineup slot. Windows checks for a walk-off after each event, including an event that scores multiple runners.

The native game handles a skipped bottom of the ninth, a home win before the third out, extra innings and a restart from the final screen. The inning break and final line scores use the original rolling nine-inning score fields. The summary also shows the player's hits, homers, walks and strikeouts.

## Verification

`source/test_game.py` compares 2,304 native pitch decisions and final RNG states with the original ARM code. It checks 2,016 post-contact results across every occupied-base mask, both batters and all three starting out counts. It compares runs, counts, base occupancy, hitter reservation and the resulting RNG. Four live defense comparisons check the identities of held and forced runners on walks with a gap. Score increments and inning transitions are compared against the original play bytes, including the 99-run cap. A separate 64-game native test produced 32 wins, 32 losses, 12 extra innings and four walk-offs.

`source/test_at_bat_viewer.py EXE --game` sends mouse input through the normal window. It checks ball flight and a fielding sequence, advances through regulation, reads the final result and starts a fresh game. The existing practice, fielding and original-versus-native checks remain in the build.
