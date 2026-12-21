# Checkpoint 41 | My League retirement and the Hall of Fame

The game registered a retiring batter and a retiring pitcher on separate profiles. After a restart, each player appeared in Mission Mode. The batter also completed Homerun Race and kept the points on a second restart.

The new replay follows the game from the last scheduled game through the registration dialog. Earlier tests of Mission Mode and Homerun Race started with players already in the Hall of Fame. Those tests still cover the original short routes.

## Save behavior

| Stage | Result |
| --- | --- |
| Insufficient funds | The batter had 1,000 G Points before the ending. The 6,000-point bonus brought the balance to 7,000. Selecting Yes displayed the insufficient funds prompt. Both Hall rosters stayed empty and the career remained on disk. The test stops before entering the store. |
| Exact fee | Each role restarted from a separate test save with 24,000 points. The game awarded 6,000 and asked for 30,000 to register. The balance after registration was zero. |
| Unlock notice | The game unlocked the Natural scoreboard. At that point the original save loader already found JAX in the first slot of the correct roster. The retired career was still present. |
| Return to menu | Acknowledging the notice removed only the retired career file. The game wrote the Hall file again. The replay checks the player and role through the original loader at both stages. |
| Mission Mode | The saved batter and pitcher each entered Mission 1 from the menu. The replay checks the name on the field, the batter swinging and the pitcher reaching a fielding play. |
| Homerun Race | The batter finished ten attempts with 723 ft on the results screen and earned two points. Both points and the roster survived a restart. |

Finish the unlock notice before closing the game. Restoring a test save taken during that notice reopened the ending when the career was selected again.

## What the tests prepare

Both careers begin with the first scheduled game from [checkpoint 40](CHECKPOINT-40.md). The ARM simulator prepares a year-ten schedule with one game remaining. To model a qualifying career, the test repeats a simulated result through the statistics manager and sets reputation. The original game determines the ending. The previous discharge tests still use their original standings.

The exact-fee test changes only the options file in a private copy saved during the ending. The 24,000 points are a test input. The bonus, charge, Hall entry, unlock and return to the menu all come from the game's own code. The executable, save format and economy are unchanged.

This verifies the retirement paths from a prepared final year. Playing every intervening year, earning the entire balance through play, registering multiple players on one profile and completing all missions remain open.

## Verification

| Replay | Sessions | Frames |
| --- | ---: | ---: |
| Batter, including Homerun Race and Mission | 6 | 11,529 |
| Pitcher, including Mission | 4 | 13,854 |
| Total | 10 | 25,383 |

The two first games account for 8,718 frames already covered in checkpoint 40. The remaining 16,665 frames cover the endings, registration, return visits and unlocked modes. Sessions ran separately from matching save boundaries. Comparisons cover every RGB565 frame, sound requests and final virtual files. The ARM and Windows versions share platform responses. The counts exclude the simulated setup.

The standalone Windows checks used two private save directories and a copy of the executable in an otherwise empty folder for each role. Mouse inputs advanced the ending, accepted registration and dismissed the notice. A second launch checked each saved roster and opened the Mission grid. These real-time checks compare selected screen regions and saved data.

## Reproduce

Follow the [Windows build instructions](../README.md#build-on-windows), then run these commands in the project directory.

```powershell
python -m pip install -r tests/requirements.txt
python build_windows.py --verify-modes
python tests/test_retirement.py baseball-superstars-ii.apk build/game
```

The long replay runs the two careers in separate processes. It uses temporary profiles. No existing player saves are needed.
