# Checkpoint 43 | Offline G Points

Click the G Points balance in the upper right or open G Points Shop. The same panel also appears when an item or Hall of Fame registration costs more than the available balance. Choose an amount to add it to this profile. Back closes the panel. The game stays offline.

## Cause and fix

The original library asked Android to open `GPointShopComponent`. Windows kept drawing the game underneath, but the controller was waiting for an invisible dialog. The two entry points need different replies to return control.

The build uses Pillow to prepare the panel from the supported APK's shop graphics. It embeds the panel and button bounds in the executable. The Windows host handles the shop UI states (32 through 35) and consumes touches while the panel is open. A grant requires a press and release on the same button. Moving off it cancels that press.

A selection calls the translated `AddGPoint` and `SaveOption` routines. This preserves the game's 999,999 limit and uses the normal profile writer. The host then dismisses the panel with the component's Back event (41, reply 2 for the balance shortcut or 3 for the shop). Back alone skips the grant. No payment request, advertising service or online gift transfer is involved. The amount on each button already represents the entire grant.

## Verification

The executable ran from an isolated folder with no sidecar files. The test opened nine successive Windows processes on one private profile, compared all five amount labels with the APK artwork and read each saved balance through the ARM option loader.

| Action | Saved balance |
| --- | ---: |
| Open shop, click outside, cancel a drag and choose Back | 0 |
| Add 3,000 from the balance bar | 3,000 |
| Add 17,500 from the shop | 20,500 |
| Add 40,000 | 60,500 |
| Add 135,000 | 195,500 |
| Add 250,000 | 445,500 |
| Cancel and close from the balance bar | 445,500 |
| Add 250,000 three times | 999,999 |
| Add 3,000 at the limit | 999,999 |

The automated My League replay starts a batter with zero G Points, accepts the store prompt, adds 3,000 and buys an 800-point item. The game shows a ten-point Hit improvement and retains 2,200 G Points after a restart.

Separate development checks covered a year-two Season profile and the batter retirement prompt. Season reopened with 8,720 points, unchanged team funds and game 1 of 45. The retiring batter had 7,000 points, added 40,000, returned to the registration prompt and paid 30,000. The ARM loader found the player on the Hall roster with 17,000 points left.

The shop is a Windows-specific offline feature. Its tests check the displayed options, mouse behavior and saved balances. The two Exhibition replays still compare every frame and sound event with the ARM game.

## Run the checks

Install the updated requirements before rebuilding. Pillow runs only at build and test time.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify
```

The points and item checks run as part of `--verify`. Private profiles, generated artwork, executables and the APK stay out of Git.
