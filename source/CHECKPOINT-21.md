# Checkpoint 21. Bases-loaded walks and scoring

Batting practice now keeps runners on all three bases and displays the first-inning score. For each batter, tap Right six times and take four pitches. After the walk finishes, press Space to bring up the next batter. The third walk loads the bases. The fourth and fifth each score one run. The sixth batter starts with the bases loaded and a 2-0 lead.

## How the APK resolves ball four

The extractor runs the pitch judge and original defense with both practice batters in every combination of one through four moving players. The WLK2 resource contains 30 sets of starting positions, destinations, speeds and minimap draws. The native reader also accepts the six older WLK1 cases. The native game computes each stride and checks arrivals on each update.

| Starting outs | Ara running from third | Medica running from third |
| --- | --- | --- |
| 0 or 1 | Home on tick 30, run credited on 31 | Home on tick 31, run credited on 32 |
| 2 | Run credited on tick 36 | Run credited on tick 36 |

With two outs, the original waits for the batter to reach first on tick 35 before posting the run. The loaded walk ends on tick 50. Native practice updates the visiting team's first-inning runs at play offset `0x130` and total at `0x142`. It retains lineup slots when two players use the same practice artwork.

At defense end, the original runner manager copies the surviving runners into the first three objects. The comparison checks that rearrangement and tracks each surviving player by lineup slot. Repeated and skipped display updates must produce the same final state and score.

## Scope

The original 21 walks matched over 957 frames. The 79 additional walks matched over 3,692 frames. The comparisons cover all 16 loaded lineups and repeated scoring across the ninth-to-first batting slot transition with zero, one and two outs. The keyboard test uses the standard Windows controls and follows five walks through the next pitch.

Scoring currently covers forced runs on walks during the opening practice half. The next target is to carry a solo home run through defense exit and the next batter. The current home-run pattern preview still ends at contact.
