# Checkpoint 29. Live defense and the stadium view

Game mode sends normal contacts and walks through the field engine. The runner manager persists between appearances and clears on an inning change. Practice retains its earlier reference plays. The CPU still uses extracted half-innings.

## Build and runtime

After extracting the flight references, `verify_windows.py` runs `compile_field.py`. It reads the supplied ELF's Thumb functions and mapping symbols, generates C with fixed branch targets and compiles the result in a separate MSVC object. A sparse data image carries the initialized fixed matchup, literal pools and launch indices with their reference seeds. The program uses a bounded address space for the original 32-bit data layout. Python and Unicorn run at build and verification time only.

`live_field.c` enters BeginDefense at 0xad114 and Run at 0xad5b4. The draw pass runs once per update and caches the stadium tiles, defenders, runners and ball for Win32 repaints. The field camera runs inside Run. The renderer applies the tile mirror operation and draws sprite parts in their original order, with depth sorting between actors. The build samples the game's RGB565 blend function for shadow and stadium overlays.

## Checks

`test_live_field.py --sweep` exercises all 1,232 launches with a varying starting out count and lineup slot, initially empty bases. This checks that each native play terminates. The differential cases additionally compare play bytes, lineup reservation, state transitions, minimap output and field draw commands against Unicorn. Cases include a single followed by a walk and another contact, a third out, a glove marker, a foul and two home runs. The ARM and native checks use the same fixed roster and resource adapter.

The game window test uses mouse input through regulation and starts a fresh game after the final score. It also checks for a visible and changing field.

The checkpoint run completed all 1,232 native plays in 82,099 ticks. Eight plays across six ARM comparisons matched 562 updates and 147,573 draw commands. The graphics test compared 832 raw images against DrawOP_COPY_Compress_16. The Windows game test finished 3-2 after 127 mouse actions and restarted. Timing can change the score between runs.

## Limits

Draw command agreement covers frame selection, operation, position, depth and order. Final pixel agreement with Android remains unverified. Team palette changes, some color effects, particles, trails, judge graphics, home-run celebrations and audio are incomplete. Windows supplies the score-presentation completion signal. The batting-to-field cut follows the last recovered swing pose and needs comparison with the original camera transition. Hit labels and summary statistics use the resulting outs, runs and base occupants. Complex scoring decisions still need independent scorer checks.
