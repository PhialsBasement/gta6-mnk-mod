# Game patches: the working combo

GTA VI, PS5, PPSA38500 v01.002.001. Every patch is in memory only: a game restart undoes it.
`mouse-pad.py` reapplies the look and camera patches itself (`gta_gamestate.GameState`). It
waits for 10 s of gameplay with no menu up after every game start, because during bring-up
the game can still move its tables and a write would land in freed memory. It then checks
every 5 s.

Addresses are IDA addresses; at runtime add the eboot base, 0x400000. The evidence for each
value is in `input_pipeline.md`.

## Camera and input

| Patch | Where | Stock | Patched | Code |
|---|---|---|---|---|
| Look clamp | 658 rip-relative fields in 236 inlined action getters (`data/gta_clamp_patches.json`) | load ±1.0 | load ±64.0 (0x9AAB4A0 / 0x9AB1F90) | `gta_patches.py` |
| Look scale | LOOK_LR / LOOK_UD action + 0x110 (actions 390 and 637 of the table at 0xD7B30EC) | 1.0 | 3.0 (`--look-scale`) | `gta_patches.py` |
| Look acceleration off | 0xB1690C0 (third person), 0xB169508 (first person) | 0.925, 0.9 | 2.0 | `gta_tuning.py` |
| Speed slew off | each camera's param 58 (vtable 0x9FB0C00), pointers at +0x68 / +0x70 | -> accel 8.4/s, decel 9/s | -> 1000.0 at 0x9AAA4B0 | `gta_tuning.py` |
| Axis snapping off | byte +0x3C of every look-input metadata (vtables 0xA2EA4D8 on foot, 0xA2EA498 aim), found through the behaviour pool | 1 (snap within 20° / 10°) | 0 | `gta_tuning.py` |

* **Look scale** gives the fast flicks: the camera uses the unclamped look value, so turn
  speed keeps growing past full stick (up to ~631 °/s heading at 3.0). 3 rather than 4:
  each stick byte is a smaller step in turn speed (finer slow aim), at the cost of the
  fastest flick (842 °/s at 4).
* **Look clamp**: the report predicts the camera does not need it (it reads the value
  unclamped). It mainly changes clamped LOOK users such as lock-on target switching.
  Reverting it while keeping the scale is untested.
* **Look acceleration**: past the threshold, holding for 0.25 s blended over 0.275 s
  to a ~1.27x faster curve, so the speed changed in the middle of a swipe. 2.0 can never
  be reached because the curve input is capped at 1.
* **Speed slew**: the camera's turn speed chased the stick at 8.4/s up and 9/s down,
  which caused start and stop lag. Pointing both limits at 1000.0 lets it follow within
  one frame. The pointers sit in heap objects that the game rebuilds with each camera,
  so `gta_tuning` re-finds the cameras (it walks the behaviour pool at 0xAE76D78, which
  takes ~0.9 s) every 30 s.
* **Axis snapping**: within 20° of vertical or 10° of horizontal the game shrank the
  minor axis, so small diagonal corrections disappeared and motion jumped at the cone
  edges. 23 look-input metadata objects carry the flag (on foot, aim, and other cameras).
* **Not patched yet**:
  * the reversal brake in 0x472F830, which cuts speed on a sharp direction change for one
    frame now;
  * the cubic response below |V| = 1;
  * the aim-mode acceleration threshold 0xB1690AC (0.975).

  See `input_pipeline.md` §12 C.

## Weather fix

| Patch | Where | Stock | Patched | Code |
|---|---|---|---|---|
| Weather fix | hook 0x14E7406 (10 bytes), new code at 0x8F6B000 (68 bytes) | `mov rdx, [0xD7970C8]; mov [r15], rdx` | `jmp 0x8F6B000; nop` | `gta_weather.py` |

In 01.002.001 the weather never leaves its winter list, so it stays sunny. This is
VI-Patch's fix (weather code by idarius, in-game month fix by ZiZc3): the new code picks
the season's weather list from the in-game month. VI-Patch puts it at 0x8F69400, where
the Unlimited Health cheat's cave also lives, so here it is moved to unused space at
0x8F6B000, with its three data reads and the jump back re-aimed (checked by
disassembly: every target is unchanged). If the hook holds anything other than the stock
or our bytes (for example VI-Patch's own weather fix is loaded), it is left alone.

## Frame-rate unlock

| Patch | Where | Stock | Patched |
|---|---|---|---|
| Frame-rate target | 0x3F73E51, 0x40D2BE1 | `mov eax, [settings fps]` | `mov eax, 60` |
| Timer floor (code) | 0x3F73ECD; 0x41EC831 | `mov eax, [..+0x614]`; `vmovss [floor], xmm0` | `mov eax, 3000`; 8 x `nop` |
| Timer floor (live) | 0xABAB49C, 0xABAB4A0 (float) | 1/30 s | 1/3000 s |
| Target frame time | 0xE3BE220 (u32), lock 0xE7BBB08 (u8) | 33333 us, lock 2 | 16666 us, lock 0xFF (auto) |

Ported from HSgod's GTA VI FPS unlocker; `gta_fps.py`, `mouse-pad.py --fps` (default 60,
0 = stock). The timer floor keeps the game at normal speed above 30 fps. With the lock on
auto, the game derives its vsync divider from the target (0x44A2E60): at 60 Hz output and
60 fps it settles on 1, a frame every refresh. On a base PS5 at full resolution the GPU
holds it near 30-35 fps; reaching 45-60 needs the render-resolution patch (TAA2U on base,
PSSR on Pro), not ported. `look_sender` averages the mouse over the game's current frame
time (read from 0xE76885C), so faster frames also mean less smoothing.

## Close-game fix

| Patch | Where | Stock | Patched | Code |
|---|---|---|---|---|
| Close-game fix | 0x65742C0 (7 bytes) | `lea rbx, [rbp-0x1ac]` (start of the save-space check) | `xor ebx, ebx; jmp 0x6574710` | `gta_closefix.py` |

Closing the game after loading a save hangs and ends in CE-108255-1: the game runs a
synchronous SAVEDATAA00 / SPACECHECK00.dat space check on the way out that does not
return. HSgod's fix (root cause by Eizovoid) skips it, reporting success (ebx = 0) to the
code that handles the result. VI-Patch's variant instead changes one argument of the
save-data call (0x65743B2: 0x20 -> 1).

## Undo

* `python3 gta_patches.py revert`: clamps and look scale back to stock.
* `python3 gta_tuning.py revert`: acceleration thresholds back to stock. A fresh process
  does not know the original slew pointers or snap bytes, so those stay patched until the
  game rebuilds its cameras or restarts.
* The weather fix, frame-rate unlock and close-game fix have no undo command; restarting the game removes
  them, and `--fps 0` keeps mouse-pad from applying the unlock.
* Restarting the game undoes everything.

## Cheats (F11, F2-F4, F6-F9)

`gta_cheats.py` applies community CheatRunner files (`data/cheats`). Each cheat is a
cave (new code in unused space at the end of the code segment) plus a hook (a jump into
it).

* Caves are written before hooks, and only while their hook is off, so nothing runs a cave
  while it is being written. Writes are split into 256-byte pieces (the ps5repl `write`
  limit).
* Hooks are swapped with `awrite`: aligned 8-byte stores, so a game thread sees the old or
  the new instruction, never half of each. A hook spanning two qwords first gets `jmp $`
  at its start, then its tail, then its head.
* Switching a cheat off restores only the hook; the cave stays, because a thread may still
  be inside it.

Mistakes that broke the game, kept here so they are not repeated:

* **Pausing the game with ptrace to write** (the old `swrite`) corrupted memory: it
  interrupts every system call the game's threads are in, file streaming included.
  Models, guns and cars broke.
* **Silent truncation**: `write` used to cut input at 256 bytes and still report
  "verified". The 257-byte Clear Wanted Level cave and the 425-byte Max Criminal Profile
  cave were left incomplete, and the game crashed at 0x936C000.
* **Faking the criminal-profile tier** by patching the tier getter 0x1642630 to return 7
  corrupted memory: its 25 callers use it for more than the player's own tier.
* **Enabling a cheat right after a load** can crash it. Turn cheats on once in the world.
* **VIper's names for the vehicle custom-item commands are swapped.** Its
  `ADD_VEHICLE_CUSTOM_ITEM` handler (PS5 0x6DA0790) calls 0x2D44E80, which queues a REMOVAL
  (it needs the item fitted, then adds it to the pending-removal list at +656); its
  `REMOVE_VEHICLE_CUSTOM_ITEM` (0x6D93A60) goes through 0x805C480 to 0x805C550, which queues a
  FIT (+648). Hooks built on VIper's names had add and remove backwards.
* **Hardware breakpoints (`ps5repl watch` on live code)** crashed the game and took ps5repl
  down with it (execute watch on the music state function 0x423C040). Never attach ptrace to
  the running game; find things statically, or have a cave record values into unused data.

## Tried and dropped

* **Flattening the response curve.** It makes slow aim coarser, not finer: at 1 °/s one
  stick byte changes the turn by 53% with the stock curve, 99% with `MAG = m` and 263%
  fully linear. The stock cubic curve gives the finest steps near zero.
* **Closed loop** (reading each frame's applied rotation through param 58 +0x40 and paying
  the difference back). A live recording confirmed the model: sign right, actual/model
  gain 1.005, input delay about 4 ms. But each frame's error is only known after the frame,
  and timing jitter makes phantom errors at the end of every motion. Paying them back
  pulled the camera backwards just as the mouse stopped ("trampoline"), so it was removed.
