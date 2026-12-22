# Checkpoint 45 | Special Items and the first My League year

## Free Special Items

In **My League** or **Season**, open **Item**, then **Special Item**. Click an icon once to unlock it and click **OK** to return to the shop. Unlocks save immediately. Clicking an owned icon shows **Item already unlocked**. The G Point Item shop continues to use the game's normal balance and prices.

| Item | Where it applies | Game benefit |
| --- | --- | --- |
| Heroes | All modes | Unlocks all ten Super Players. The next visit to the main menu can also announce the hidden Special team. |
| Agent | All modes | Increases the game's match earnings by 50%. |
| Immortality | Separately for batter, pitcher and Season | Removes illness, injury and negative skills. |
| Super Eagle | Separately for batter and Season | Enables permanent Eagle Eye. |
| Awakening | Separately for batter and pitcher | Adds three Super batting chances or four Super pitches. |
| Top Negotiator | Season | Increases trading success by 20% according to the in-game description. |

The first Heroes click in the previous build stopped at `0x186e6e` inside the Android billing request. The Windows host now handles the request only when the Special Item controller calls `SendBuyItemLog` with its mapped item. It skips the billing overlay and continues through the controller's own `ApplyBuyPaidItem` and notification path. The game checks ownership, applies the effect and serializes the save. The host changes the price and notification labels in memory. No payment, network request, receipt or separate unlock file is involved.

## Checks

- The automated shop tests start from three empty profiles and open all 14 slots across the three shops. They compare saves before and after clicks, including empty slots, immediate repeats and a restart from the save taken while the unlock notice is visible.
- The original ARM library opens those Windows saves and checks the ten players, the global and mode-specific flags, the Eagle Eye counter and a zero G Points balance. The offline unlock itself is a Windows feature.
- Live My League tests show the pitch locator with Super Eagle and a change from two to six Super pitches with Awakening. Using a Super pitch left five. Replaying the same pitching appearance with Agent raised the saved reward from 10 to 15 G Points.
- Two additional Windows runs played nine scheduled games apiece with every available upgrade active. After restarting and dismissing the coach's review, each career advanced to game ten with its record intact. The ARM reader confirmed all unlocks and the earned balances of 15 G Points for the batter and 85 for the pitcher.
- Standalone Windows tests use a private profile with both careers. They unlock all five batter items, restart into the pitcher, verify that only Heroes and Agent carry over, unlock the two pitching upgrades and restart into the batter. Season has a separate profile. Each game folder contains only the executable.

The tests check the saved upgrades. They do not measure the long-run trade probability or exercise every condition that Immortality can remove.

## My League progression

The longer test starts from a blank profile for each role. It plays the introduction and every scheduled game, watches the current drawing routines and sends mouse taps for the player's turns. The game simulates the other players. Neither route uses Special Items, free G Points, edited records or skipped dates.

| Career | Regular games | Postseason games played | Windows frames | Taps | Saved G Points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Batter | 45 | 5 | 60,227 | 1,607 | 10 |
| Pitcher | 45 | 0 | 93,406 | 3,285 | 1,280 |

Both routes pass the year-end awards, international results and contract renewal. The pitcher also has a position choice. Both set objectives and reopen the year-two standings. The ARM library independently reads the new year, game number, salary and G Points from the Windows saves. The full seasons ran on Windows. A complete ten-year career remains unverified.

For this checkpoint the long test ran in parallel sections. Each section used the previous session's saved profile and reproduced the saved files byte for byte. The command below plays those sessions in order for each role.

## Reproduction

The standard verification includes the Special Item tests. The longer first-year test runs separately and uses two workers. Both use private profiles.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify
python tests/test_league_year.py baseball-superstars-ii.apk build/game
```
