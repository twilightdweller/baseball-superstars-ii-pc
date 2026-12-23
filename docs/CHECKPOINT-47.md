# Checkpoint 47 | A complete GBC title

The Dragons won all three rounds of GBC with ordinary gameplay input. Every inning ran on Windows, including the tenth in the semifinal. The test starts a new profile, adds 3,000 G Points through the free menu, creates a Season team and enters Tournament.

| Match | Score | Innings | Game reward | Series bonus | Balance after bonus |
| --- | --- | ---: | ---: | ---: | ---: |
| Quarterfinal against the Lions | 7–3 | 9 | 108 | 500 | 3,608 |
| Semifinal against the Superstars | 9–8 | 10 | 135 | 1,000 | 4,743 |
| Final against the Gamevils | 9–8 | 9 | 118 | 1,500 | 6,361 |

## What ran

The test follows the game's drawing routines to time clicks on the scoreboard, player panels, pitch controls and swing button. It uses **Time** to change pitchers. Development trials tried different inputs from copies of inning saves. The checked-in route specifies one input plan per visit. It never sets the score, edits player statistics or calls the simulator to skip an inning.

The route reopens the game's own save at each inning break through the ninth. The last semifinal visit includes both the ninth and tenth. The Dragons entered that visit down 5–6. The final ended after the top of the ninth with the home team ahead.

## Checks

- All 27 visits ran with full rendering in separate test sessions. Together the games took 76,662 frames and 2,088 taps. Each visit reproduced the selected input sequence and saved files. The test checks the last screen and profile digest for each visit.
- Each save was reloaded through the Windows profile store and checked against the next visit's starting files. The original Season team file remained identical throughout.
- The three bonus visits and the subsequent launch matched the ARM library across 1,612 frames. After the title, the Tournament file was gone and the next launch offered a fresh competition with 6,361 points. The full games received Windows checks only.

The earlier [opening-game losses](CHECKPOINT-44.md) still cover elimination. A complete International League title through every inning remains unverified.

## Reproduction

The command below runs the selected visits in sequence using temporary test saves.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify
python tests/test_gbc_run.py baseball-superstars-ii.apk build/game
```
