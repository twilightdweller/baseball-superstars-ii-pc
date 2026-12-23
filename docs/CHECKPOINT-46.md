# Checkpoint 46 | My League from opening day to the Hall of Fame

The two test careers start with empty profiles. Each plays eleven seasons of 45 scheduled games, retires and registers in the Hall of Fame. Together they complete 990 scheduled games. The batter also plays five postseason games in the first year. These runs use ordinary controls, including the built-in simulation between appearances. Neither career has an edited record, a forced season number or a manually assigned balance.

## Contract decisions and saves

The players renew contracts for the first five years. Both then face dismissal. The runs accept the offer to continue for 10,000 G Points after each of years six through ten. They select 40,000 from the free store twice, in years six and ten. The ARM library reads the year, first game, salary and balance from every annual Windows profile.

| Start of year | Salary | Batter G Points | Pitcher G Points |
| --- | ---: | ---: | ---: |
| 2 | 2,200 | 10 | 1,280 |
| 3 | 2,300 | 35 | 2,058 |
| 4 | 2,400 | 60 | 2,821 |
| 5 | 2,500 | 65 | 3,605 |
| 6 | 2,600 | 75 | 3,739 |
| 7 | 2,600 | 30,090 | 33,896 |
| 8 | 2,600 | 20,118 | 24,091 |
| 9 | 2,600 | 10,123 | 14,293 |
| 10 | 2,600 | 141 | 4,416 |
| 11 | 2,600 | 30,171 | 34,568 |

The year-six batter has 90 points at dismissal. Two additional runs start from that save. Declining preserves the ending after a restart. Accepting with insufficient funds opens the store. Adding 40,000 and accepting again leaves 30,090 in year seven, the same as funding the balance before the conversation.

## Retirement

Year ten can end with another offer to continue. In year eleven, both players reach the retirement party and credits. The test checks the ending bonus, the 30,000-point registration fee, the field item notice and the Hall of Fame roster. The active career slot is removed when the game returns to the main menu.

| Role | Before bonus | Bonus | After registration |
| --- | ---: | ---: | ---: |
| Batter | 30,176 | 6,000 | 6,176 |
| Pitcher | 34,717 | 6,000 | 10,717 |

## Mission progress

The newly registered batter gets two hits in Quest for stardom, beats Cycci in Loser Magician and reopens the list with Carpe Diem available. Each win earns 500 points, bringing the balance to 7,176. The test checks the cleared counts and unchanged Hall roster. A separate run repeats these missions with the earlier qualifying record from [checkpoint 41](CHECKPOINT-41.md).

The registered pitcher closes out the ninth inning in Mission 1. Reopening Mission Mode shows one win, Mission 2 available and 11,217 G Points. The Windows replay checks the mission screens and the original option reader confirms the balance.

## Reproduction

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify-modes
python tests/test_retirement.py baseball-superstars-ii.apk build/game
python tests/test_league_year.py baseball-superstars-ii.apk build/game --fast --through-year 11
```

The long test keeps verified annual profiles in `build/game/league-tests`, separate from player saves. To repeat a single season after the preceding season has passed, use the command below. Omit `--fast` to render every frame. Without year arguments the test plays the first season.

```powershell
python tests/test_league_year.py baseball-superstars-ii.apk build/game --fast --role batter --start-year 6
```

## Verification limits

- The extended Windows build checks passed. The retirement suite matched 28,456 frames across 14 sessions. The two batting wins and their restarts also matched all 3,073 frames in a separate comparison using the batter from the eleven-season run.
- The yearly runs were checked in sections using the preceding save. Each restart checks a digest of the saved files before continuing.
- Fast mode skips 177 drawing routines in the test DLL during long stretches of play. It keeps the game clock, input, simulation and save logic running. The mask is per instance and absent from the game executable. Fast runs check progression and saved state. They provide no pixel comparison for the skipped drawing.
- These are two completed career routes. Other records, choices, championships and endings can give different results.
