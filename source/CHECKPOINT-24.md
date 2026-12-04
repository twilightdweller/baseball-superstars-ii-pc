# Checkpoint 24. A walk followed by a two-run home run

In a fresh process, use `--at-bat --seed 7`. Move the target right six times and take four pitches. When the walk finishes, press Space for Medica. Keep the target centered and press X about 0.30 seconds after starting the next pitch. For the reverse order, start with seed 169, take a called strikeout with Ara, walk Medica, then swing with Ara.

## The next pitch after ball four

Ball four sets the action to 2 in both the play and the defense environment. The first comparison skipped the next pitch's initialization. The original defense then treated the new contact as another walk and exited on tick 46 with no runs.

The comparison now runs the action stores in `CBBGGameRun::INIT_HANDLER_GSTATE_PITCH`. The instruction at `0x1726a6` loads 1. Instructions at `0x1726cc` and `0x1726d8` write it to play offset `0x26` and defense environment offset `0xc0`. The harness executes that block with the original register inputs and skips unrelated pitch animation setup. The Windows viewer sets the same fields when a delivery begins.

## Both batting orders

The original runner manager stays alive through the walk, lineup change and home run. The lead runner's position at the start of defense depends on who walked. Ara starts at (-159, 0, -1230), matching her lead after the supported single. Medica starts at (-159, 0, -1223). The native movement code uses each player's extracted starting point, destinations and speed.

| Runner on first | Batter | Runner reaches second / third / home | First run | Second run | Defense ends |
| --- | --- | --- | ---: | ---: | ---: |
| Ara | Medica | 22 / 51 / 81 | 82 | 123 | 184 |
| Medica | Ara | 23 / 53 / 84 | 85 | 119 | 180 |

The HR03 resource has four records per direction, covering each batter with empty bases and with the other player on first. The build regenerates this resource from the APK. The existing single comparisons independently check that the walk-derived Ara route and minimap also match the single.

## Coverage and boundaries

The 18 new comparisons cover 3,276 defense frames. They check positions, base occupancy, score changes, outs, minimap commands, lineup advancement and the next pitch. Windows keyboard tests exercise both orders, including a prior strikeout. The supported cases require the first shuffled home-run variant of a direction. Two or more runners, an intervening batter and back-to-back appearances by the same practice player at lineup wrap remain unresolved for home runs.
