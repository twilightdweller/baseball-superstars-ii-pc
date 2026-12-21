# Checkpoint 40 | Season championship, careers and tournament saves

A new Dragons team finished its first Season, won the championship and resumed in year two. This checkpoint adds replays and save checks. The executable, rules, unlock requirements and save format are unchanged.

## Season from a blank profile

The replay sets up the team, chooses goals and trains before entering Chance Play. It uses only taps and the game's own saves. The game simulates the action between chances. The replay restarts after training and every nine regular-season games through game 36.

| Stage | Result |
| --- | --- |
| Regular season | The Dragons went 30-15, finished first and hit .280. They met all three goals. The balance rose from 204 to 1,704 G Points. |
| Championship | The Dragons beat the Tigers 3-1 in game seven. They entered International League with 1,717 points. |
| First-place achievement | The next launch awarded 3,000 points. A later launch retained 4,717 without another payout. |
| Season International League | The All Stars lost 4-1 to Dominica. The coach offered new objectives. After selecting three, the next restart showed year two, game 1 of 45. |
| Separate return visits | One visit reopened the postseason bracket. Another used the championship save to select the earned All Stars in Tournament and reach the matchup against Korea. |

The two return visits use independent copies of the respective saves. Starting Tournament must preserve the Season slot byte for byte.

## My League

Both roles start from empty profiles. The batter wins the first scheduled game. The pitcher finishes the first scheduled game with a 2-4 loss, two strikeouts and five G Points. Both standings survive a restart.

For the late-career tests, the ARM game loads the next matchup and simulates all five games on each of 43 dates. The test checks that every club has 44 decisions. It uses the game's year setter to prepare year ten. A second copy of the batter standings uses year one to exercise salary negotiation, new goals and the year two restart.

Both final-year tests play the remaining game and reach discharge. They decline the offer to spend 10,000 points and verify that selecting the same career after a restart returns to the ending. These tests skip intervening career years. Successful retirement and Hall of Fame induction remain unverified.

## GBC tournament

The game selects the opponents and saves each new matchup. For each round, its ARM simulator advances a private copy to the start of a ninth-inning half with a Dragons lead. The tests use different clock offsets to obtain these scores. Windows and ARM then resume from identical saves and receive the same pitching inputs.

| Round | Result |
| --- | --- |
| Quarterfinal | The Dragons held off the Lions 7-5, received a 500-point series bonus and reopened the semifinal. |
| Semifinal | The Dragons beat the Superstars 5-4, received 1,000 points and reopened the final. |
| Alternate semifinal | Different pitches from the same save led to an 8-5 Superstars win. The next launch offered a new tournament with 638 points. |
| Final | The Dragons beat the Gamevils 4-2, received 1,500 points and returned to the menu. The next launch offered a new tournament with 3,223 points. |

Both elimination and the title must remove exactly `game_t.sav` from the virtual files. The Season save must remain intact. The replay covers the finishes and transitions. Playing all three games from the first pitch remains unverified.

## Verification

| Replay | Sessions | Frames |
| --- | ---: | ---: |
| Season and return visits | 10 | 72,866 |
| My League | 9 | 18,603 |
| GBC and alternate ending | 10 | 10,534 |
| Total | 29 | 102,003 |

The comparisons check each RGB565 frame, sound requests and final virtual files against the supplied ARM library. Both versions share platform responses. The totals exclude fixture preparation and include repeated gameplay when a test revisits a save.

For this run the long Season sessions ran in parallel from saved boundaries. Their profiles matched the preceding outputs, including the two branches. The replay's 4,375 taps and screen checks matched the recorded sessions. The GBC loss ran separately from the championship route using the same semifinal save.

Four launches of the standalone Windows executable checked the first-place award, its persistence, the Season International League bracket, year two and the new GBC tournament menu. These checks used private profiles, mouse messages and selected screen regions. The game directory contained only the executable. Both short Exhibition replays, 21 standard mode sessions, 11 extended sessions and Windows profile recovery tests also passed.

## Reproduce

Follow the [Windows build instructions](../README.md#build-on-windows), then run these commands in the project directory.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify-modes
python tests/test_season.py baseball-superstars-ii.apk build/game --arm
python tests/test_careers.py baseball-superstars-ii.apk build/game
python tests/test_tournament.py baseball-superstars-ii.apk build/game
```

The three long tests run separately from the build. Omit `--arm` on the Season command for a faster Windows run with screen and save checks. The other two tests require the ARM library for setup. All three use temporary save directories. If the APK is elsewhere, pass its path to the build and each replay.

See [checkpoint 39](CHECKPOINT-39.md) for Exhibition and the runtime performance measurements.
