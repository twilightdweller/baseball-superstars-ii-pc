# Checkpoint 36. A complete Exhibition inning and Windows audio

The original application played a complete inning in Exhibition. The main replay bats with a regular lineup, records three outs, takes the mound and throws 21 pitches. A full-count strikeout with the bases loaded ends the first inning at 0–0. Henson comes up for the Dragons in the second. The separate nine-inning batter game remains available.

## Run it

With the matching APK, Visual Studio 2022 C++ Build Tools, the Windows SDK and Python 3.11 installed, run these commands from the checkout in PowerShell.

```powershell
python -m pip install pyelftools unicorn Pillow imageio-ffmpeg==0.6.0
python verify_windows.py --verify-startup
.\Play-Original-Menu.cmd
```

Choose **Exhibition**, click the centered name and select **New Game**. Select both teams and confirm the stadium, super players and game information. Click the field to dismiss the introduction. The lower-right bat button swings. When pitching, choose a pitch type, click a target on the enlarged plate and click the yellow ring as it fills. **M** toggles sound, **F5** restarts with a new in-memory profile and **Esc** exits.

After the startup build, run the additional CPU scoring comparison from the repository root with the command below. Its report goes to `build/startup/fastballs-coverage.json` so the full-inning report stays intact.

```powershell
python source\test_display.py baseball-superstars-ii.apk build\startup\bs2-live-field.dll build\startup --fastballs
```

## Two failures on contact

The [previous build](CHECKPOINT-35.md) stopped on frame 514 when the game requested vibration. Windows now acknowledges `androidVibrator` at `0x187010`. A mouse receives no physical feedback.

The next failure appeared on frame 940. The original `ScreenZoomBlur` effect needed the C++ runtime to initialize a function-local lookup table. The single-threaded host implements the ARM guard acquire and release operations at `0x77838` and `0x776c4`. The replay checks that the guard at `0x1fc8b4` is initialized in both executions. The game still computes the effect, ball flight, fielding and outcome.

## Display

Windows previously cleared the visible client to black before scaling the latest game image. It now draws the margins and image into a reusable offscreen bitmap and presents them with one copy. Resizing recreates the bitmap.

The game itself sends 104 black uploads during boot and two more at each of three transitions, frames 186–187, 351–352 and 386–387. The window opens on the first visible image. During play it holds the last image for up to two consecutive all-black uploads. A third blank upload displays black. This presentation choice applies to every mode. The clock, touch events, sound requests and raw frame comparison continue on every tick.

## Sound

The build decodes the APK's 56 numbered Ogg files into 7,737,344 stereo sample frames at 44.1 kHz in the tested build. The executable embeds 16-bit PCM as resource 103. FFmpeg is a build dependency. The executable uses Windows XAudio2 at runtime.

The host forwards `playAndroidSound` at `0x18709c` and `stopAndroidSound` at `0x187058`. The APK's `SkeletonUIControllerView.OnSoundPlay` and `NexusSound.playSound` determine the resource ordering and volume steps. Looping music and one-shot effects have separate voices. A subsequent request replaces the sound in its own channel. A zero-volume loop request stops the music. The stop-all request clears both voices. If the output cannot open, the title reports **Audio unavailable** and the game can continue.

## Verification

| Check | Result |
| --- | --- |
| Full inning | 107 taps over 2,968 consecutive frames. All 455,884,800 RGB565 pixels matched the ARM library's texture uploads. The 2,858 nonblank frames contained 2,709 distinct images. The in-memory profile matched across 19 files and 38 transfers. |
| Pitching | The replay chooses four pitch types, aims at six locations and clicks the meter six to eleven frames after aiming. The final strikeout triggers vibration on frame 2,832. The second inning becomes visible on frame 2,915. A separate checksum pins the final screen with Henson batting. |
| CPU scoring | An alternate route uses 76 taps over 2,850 frames and lets the pitching meter expire. The player throws eight pitches and the CPU scores four runs. All 437,760,000 pixels, 19 files and 34 transfers matched. |
| Android requests | All 96 sound events in the full inning and 61 in the scoring route matched in frame number, order, ID, volume and loop flag. The original issued 11 and eight vibration requests respectively. |
| Translation coverage | The main replay reached 2,204 translated entry addresses and the scoring replay reached 2,210. Including boot, the union is 2,226. These counts exclude platform calls. |
| Windows audio | All 56 clips contained nonzero samples. Malformed buffers were rejected. XAudio2 meters detected both menu music and bat contact while the master was muted. Replacement, volume, looping, music-only stop, all-stop and mute passed. The device check is skipped if no audio output can open. |
| Standalone window | Matched menu and first-inning labels, tested wide, tall and double-size clients, sent 12 swing-button presses, restarted with F5 and exited with Esc. All client samples after the menu appeared were nonblank. |
| Additional resize check | All 240 captures during repeated resizes were nonblank. The process started and ended with five GDI objects. The mute key toggled once per press while minimized. |
| Shared runtime | Both locale and reload checks, 1,396 arithmetic results, both roster sets, 2,232 CPU half-innings, 24,359 pitches and 64 scripted games passed. The separate batter game's test harness also completed 25 accelerated games with 856 runner commands, 210 inning changes and 2,283 CPU pitches. |

The replay uses the same starting time and 55 ms steps on both sides. A 30-second timeout per ARM call avoids counting every executed instruction in the long display comparison. Each call must still return to its expected address. Other reference tests retain their instruction limits.

## Limits

The two replays share the same matchup and opening sequence. The full-inning comparison exercises the translated runtime with scripted touch events. The separate real-time Windows mouse test reaches the first inning and attempts swings. Nine-inning stability through the original menu, durable saves, other game modes and Android overlays remain open. The pixel comparison ends before display scaling. Window captures cannot measure physical monitor flicker. The sound checks cover commands and Windows signal levels. Android speaker timing and device-specific mixing remain unverified.

Only the source, tests and documentation belong in the public repository. The APK, translated game, decoded audio, artwork, executable, profiles and test captures stay local.
