# Checkpoint 30. Field colors and frame comparisons

The ordinary defenders in the fixed matchup use palette zero from defender.mpl. Three colors differ from the embedded palette. The renderer now carries the draw parameter through the field command buffer and handles RGB replacement, saturated RGB addition and additive effects alongside the existing shadow blend. The ART3 atlas keeps per-part operations separate from the sprite opacity mask. Rebuild the executable and atlas together.

## Evidence

The expanded live field comparison covers 666 updates and 174,848 drawing requests, including a defender flash and a seven-frame effect. It compares draw parameters and checks the selected defender palette against the APK.

The field raster test renders three plays with the Windows compositor. It separately replays the same ordered requests against the APK's compressed RGB565 drawing primitives. It uses the source images and palette directly and compares every RGB pixel at 480 by 320. Groups 18, 16 and 21 ran for 43, 61 and 160 frames respectively. All 40,550,400 pixels matched across 73,506 ARM drawing calls.

The test shares scene selection, sprite layout conventions and depth ordering with Windows. It excludes the Windows scoreboard and cannot detect an omitted Android layer. Ball trails, particles, celebrations, other uniforms and camera transition timing need further work. The mouse test completed regulation in 135 actions, finished 9-2 and restarted.
