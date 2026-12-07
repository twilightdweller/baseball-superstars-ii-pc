# Checkpoint 26 | Native batting trajectories

On contact the viewer now calls `bs2_generate_flight` in `trajectory.c`. The original also calculates a buffer before moving the ball. The new code owns that calculation and gives the existing movement code a caller-owned buffer. The viewer embeds 56,868 bytes of launch data in resource 106. The previous 637,208-byte flight file remains a build and test reference.

## Recovery

The extractor reads the Q18 position and velocity at entry to `CCLParabolaMovement::CalcTrajectory` (0xb6d40). Native C integrates at triple vertical scale, applies air and rolling drag, walks the first ground crossing (0xb7458), damps bounces, inserts intermediate samples and smooths the first five positions with the existing Bezier routine (0xb73d6). The distance test follows the component rounding in `xLength3` (0xbb2f4).

The BL01 file indexes 24 pattern groups by shuffled order. Each launch stores six signed components, the untouched foul verdict and a response count. Each response gives a sample index, kind, position and velocity.

- 950 of 1,232 paths use only launch position and velocity for motion.
- 196 use a fence correction returned by `CheckTrajectory` (68 intermediate and 128 full samples, captured at 0xb7174 and 0xb6fd2). The solver retries the rejected sample.
- 86 use a total of 189 randomized rebound velocities captured at 0xb7336.

The APK still supplies the launch selection data, foul calls and stadium responses for the extracted seed sequence. The field camera uses a separate launch. Fielder pursuit and throw decisions still run during extraction.

## Verification

`python verify_windows.py --quick-flight` builds a small DLL and compares all 51,442 XYZ samples, lengths, foul flags and order wraps with cached references. The default verification still runs the original ARM routines, including the movement and foul judges. Three extra grounders change horizontal velocity by -1, +0.5 and +2 Q18 units and call 0xb6d40 directly.

The targeted Windows run matched 53,906 movement ticks, 313 untouched fouls and 6,518 defender collision queries. All three modified launches matched. The viewer passed the keyboard and rendering suite through the grand slam, foul and next-batter cases. Swing, taken-pitch and Bezier regression tests passed. This checkpoint did not repeat the entire clean build.

The next gameplay check remains a fly ball with a runner on first. Compare the runner's decision, catch, outs, occupancy and next pitch. For independent physics work, target the stadium tests in 0xb5ef8 and the random rebound branch at 0xb727c.
