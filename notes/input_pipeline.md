# GTA VI (PS5, PPSA38500 v01.002.001): right stick to camera rotation

Addresses are IDA offsets (image base 0). At run time the eboot is at 0x400000, so a
live address is 0x400000 + the IDA address. Heap addresses quoted from live reads are
for one session only. They change after a restart.

Every claim carries a tag:

* **VERIFIED-code**: read in the decompiled or disassembled code.
* **VERIFIED-live**: confirmed by reading the running game through ps5repl, read-only.
  Most of these readings were taken while the player was moving the right stick.
* **INFERRED**: a reasoned conclusion that was not checked directly.
* **OPEN**: not resolved.

Live capture: `probe_look.py` (in this directory) ran for 90 s while the player moved
the mouse through mouse-pad. It captured 1364 frames, with the look patches applied
(look scale 4.0, clamp patch on). Its raw output is in `re/decompiled/probe_run1.txt`
and is temporary.

---

## 0. Summary

The full verified chain for on-foot looking is below. Indented lines are code
details; the right-hand notes give where each step happens.

```
DualSense byte b (0..255), per axis
 -> f = b/127 - 127.5/127, clamped to +-1               PadSlot_Update 0x84123B0
 -> radial scaled deadzone on |(rx,ry)|                 same function
      inner dz = 0.01 + 0.049 * DeadzoneSetting(0..10)  (now 4, so 0.206)
      outer dz = 0
      t = (|r| - dz) / (1 - dz), direction kept
 -> float event to the input mapper (only when the value changes)
 -> action value LOOK_LR / LOOK_UD = t (equals the pad float)
 -> camera look-input behaviour (CamBeh_LookInput_Update 0x1B80980):
      v = (-LR * scale, -UD * scale)                    NOT clamped (scale 1 stock, 4 patched)
      axis snapping: within 20 deg of vertical, the X part shrinks to 0;
                     within 10 deg of horizontal, the Y part shrinks to 0
      m = min(1, |v|)
      MAG = min( curveA_set(m), m )                     curve A is about 0.864*m^2 (set1)
      (an A->B blend "edge ramp" exists; it never triggered on foot)
 -> camera look-speed parameter (CamParam_LookSpeed_Apply 0x4B97680), each frame:
      speedFrac moves toward MAG at up to +8.4/s and down at -9.0/s
      reversal brake: on a sharp direction flip, speedFrac *= (1 - |n|)
      rotation per frame (rad) = speedFrac * dt * DtoR * S * V * (MaxHeadingSpeed, MaxPitchSpeed)
        V  = v (the raw, unnormalised vector)
        S  = 1.65 (look sensitivity at slider maximum 14/14)
        on foot: MaxHeadingSpeed = 170 deg/s, MaxPitchSpeed = 108 deg/s
        dt = 1/30 s, a fixed step; the game runs at 30 fps
```

Steady state on foot, with the current settings, gives (VERIFIED-live, median
actual/model 1.003 over 695 frames):

    heading_rate (deg/s) = MAG(m) * 1.65 * 170 * Vx = 280.5 * MAG(m) * Vx
    pitch_rate   (deg/s) = MAG(m) * 1.65 * 108 * Vy = 178.2 * MAG(m) * Vy

* **Below |V| = 1:** the response is roughly cubic (rate is about 0.864·|V|²·Vx·280.5).
  It is also slew-limited, so it trails the input.
* **At or above |V| = 1:** MAG stays at curve(1) = 0.75 and the rate is exactly
  linear in V: about 210 °/s per unit of Vx and 134 °/s per unit of Vy.
* **Why scale 4.0 is faster:** V is not normalised and the camera never clamps the
  action value. Scale 4 lets |V| reach 4.
* **The clamp patch:** the ±64 clamp patch has no effect on this camera path,
  because this path never clamps (section 6).

Main causes of the "bumpy / non-linear" feel and of the drift:

1. The response is cubic below |V| = 1 and linear above it. The calibration LUT does
   not model this correctly.
2. The game's deadzone is **radial**. mouse-pad compensates it **per axis**. The LUT
   adds a jump of about 0.2 to any axis that has a tiny amount of motion. On the minor
   axis this produces large spurious motion, most often vertical during horizontal
   swipes. This is the most likely source of the drift (section 11).
3. Axis snapping (20°/10°) removes small off-axis components. Near-horizontal motion
   loses its vertical part and near-vertical motion loses its horizontal part.
4. The speed slew limiter (8.4/s up, 9/s down) and the reversal brake make short
   flicks and back-and-forth motion lose distance.
5. The game takes one pad sample per frame, at the start of the frame, at 30 fps.
   mouse-pad's one-frame holds therefore get sampled 0, 1 or 2 times when timing
   jitters.

---

## 1. Reading the pad (libScePad)

### Imports

Import NIDs were resolved with the standard SHA-1 NID scheme (VERIFIED-code).

| NID | function | PLT stub |
|---|---|---|
| hv1luiJrqQM | scePadInit | 0x8F67370 |
| xk0AcarP3V4 | scePadOpen | 0x8F67380 |
| YndgXqQVV7c | scePadReadState | 0x8F67390 |
| gjP9-KQzoUk | scePadGetControllerInformation | 0x8F673A0 |
| fCWdlnmB1Ks | (unidentified scePad function) | 0x8F673B0 |
| … | scePadClose, SetTriggerEffect, SetVibration, SetLightBar, ResetLightBar, GetTriggerEffectState | |

`scePadRead` (the buffered read) is **not imported**. The game reads only the latest
state.

### Callers

* `PadMgr_Init` 0x6F525F0: opens the pads and reads each once.
* `PadSlot_Update_ReadState_Deadzone` 0x84123B0: the per-frame read.

### Per-frame timing

The frame function `Game_FrameUpdate` 0x113C130 spins on `sceKernelUsleep(1000)` until
the next frame is due. It then calls `Input_FrameUpdate` 0x113DC80 **once**.

`Input_FrameUpdate` calls `PadMgr_UpdateAll` 0x840F780. That in turn:

* updates the IME keyboard;
* calls `PadSlot_Update` for the 4 static pad slots at 0xE063630, 0xE063BF0,
  0xE0641B0 and 0xE064770 (0x5C0 bytes each);
* calls `Pad_EmitInputEvents` 0x8B95A0 for each connected pad.

So the pad is sampled **once per game frame, at the start of the frame, as the latest
state** (VERIFIED-code). Inputs that change between two frames are lost.

Frame rate (VERIFIED-live):

* The frame counter at 0xE768854 advanced 60 frames in 2.0 s.
* dt at 0xE76885C (also 0xE76887C and 0xE79116C) is exactly 0.0333333.
* 0xE768864 holds 30.0.

The game runs a **fixed 30 fps step**.

### Byte to float conversion (0x8412A1C onwards)

VERIFIED-code:

```
f = byte * 0.007874016 (= 1/127) + (-1.003937) (= -127.5/127)     for lx, ly, rx, ry
f = clamp(f, -1, +1)
```

So the game reads byte b as (b − 127.5)/127:

* Byte 128 gives +0.003937.
* Byte 127 gives −0.003937.
* 0 and 255 give ∓1.0039, which is clamped to 1.

There is no Y inversion at this stage: byte 0 (stick up) gives −1. Trigger values use
byte/255.

### Pad slot layout (VERIFIED-code and live)

| offset | content |
|---|---|
| +0x30 | button bits |
| +0x38 / +0x3C | left stick x, y, after deadzone |
| +0x40 / +0x44 | **right stick x, y, after deadzone** |
| +0x48 / +0x4C | L2, R2 |
| +0x98 | adaptive-deadzone learner, left stick (0x94 bytes) |
| +0x12C | adaptive-deadzone learner, right stick |
| +0x1C0 | left stick observed range [minx, miny, maxx, maxy] |
| +0x1D4 | right stick observed range |
| +0x1D0 / +0x1E4 | range-derived outer deadzones |
| +0x470 / +0x474 | **inner-deadzone override, left / right** |
| +0x478 / +0x47C | outer-deadzone override, left / right |
| +0x5B0 | scePad handle |

---

## 2. Deadzone

### 2.1 Radial scaled deadzone (PadSlot_Update)

VERIFIED-code (0x8412C5C to 0x8412DF0):

```
r     = (rx, ry)                    clamped floats
inner = (ovr_in  >= 0) ? ovr_in  : learned_dz        ovr_in  at pad+0x474 (right stick)
outer = (ovr_out >= 0) ? ovr_out : 1 - min_extent    ovr_out at pad+0x47C
if |r| < inner:  out = 0
else:            out = r * clamp((|r| - inner) / (1 - inner - outer), 0, 1) / |r|
```

* It is **radial**: it uses the magnitude of the 2-D vector, not each axis.
* It is **scaled**: the output starts at 0 at the edge of the deadzone, so it has no
  jump.
* It applies to the pad float before anything else. So it comes before the action
  scale, the clamp and the camera curve.

### 2.2 Where the override comes from

`Pad_ApplyDeadzoneSettingForActivePlayer` 0x8B7B20 runs when the active player or pad
changes (VERIFIED-code):

```
ovr_in(L,R) = clamp01( min(1, setting * 0.1) * (2 * devDZ - 0.01) + 0.01 )
ovr_out     = 0
```

* `setting` is a u32 pair at 0xD7B3094 (left, right), range 0..10. This is the
  in-game **deadzone** slider.
* `devDZ` is a device default from vfunc+0x90. It is 0.25.

Live values (VERIFIED-live): setting = (4, 4), so ovr_in = 0.4 × 0.49 + 0.01 =
**0.206**. ovr_out = 0. The other, unconnected slots still hold the init default of 0.25.

Range of the slider:

* 0 gives a deadzone of **0.01**.
* 10 gives a deadzone of 0.50.
* Each step adds 0.049.

### 2.3 Adaptive deadzone learner (`Pad_AdaptiveDeadzoneLearner` 0x840EF70)

VERIFIED-code. The learner keeps a 20-bin histogram of the stick's magnitude while it
is "stable near rest". The bin width is 0.05 × maxDZ (maxDZ = 0.333 for sticks). The
learned deadzone is the 90th-percentile bin edge. It uses a ring buffer of the last 10
magnitudes and stops after 250 samples.

Live (VERIFIED-live): mouse-pad's slow mouse motion has already pushed the right
stick's learned value to **0.25**.

**This value is unused** while the override is ≥ 0, which is always the case in
normal play. It only matters if the override were negative.

### 2.4 Outer deadzone

The range-derived outer deadzone is 1 minus the smallest observed extent, with extents
clamped to [0.9, 1]. It is ignored because the override is 0.

### 2.5 Idle byte 128

Idle 128/128 gives (0.0039, 0.0039), magnitude 0.0056. That is below 0.206, and also
below the minimum possible deadzone of 0.01.

The output is exactly 0 and no events are sent (VERIFIED-live: the pad floats read
0.0 while idle). **There is no Y bias or asymmetry in the pad stage.**

### 2.6 Second, legacy deadzone (`PlayerPad_LegacyUpdate_013Deadzone` 0x8B8C80)

VERIFIED-code. This builds CPad-style integers:

```
v'  = |v| <= 0.13 ? 0 : sign(v) * (|v| - 0.13) / 0.87
int = floor(127.5 * v')
```

The integers are stored at player+0x254..0x260. The camera look path does **not** use
them. It uses the float events (section 3). They may matter for legacy consumers such
as minigames and menus.

---

## 3. Events, input mapper and action values

### Events

`Pad_EmitInputEvents` 0x8B95A0 pushes an event when a value changes. The event is
`{source = 0x30CCxx | padIndex, type 3 (axis), value}`. The right stick uses CC = 0x12
(x) and 0x13 (y). The value is the float from pad+0x40/+0x44, after deadzone. Events
go through `Delegate_Invoke` 0x840FA30 to the mappers (VERIFIED-code).

### Mapper

`ioMapper` objects:

* gameplay: 0xD7B30A0;
* secondary: 0xD7B69B0.

`ioMapper_Update` 0x21DA0F0 handles both.

### CControl

The gameplay CControl is at 0xD7B2DE0. The mapper sits at +0x2C0. An
enum→action table at +0x2A90 holds `{u16 actionIndex, u8 ctxGen}` per enum.

* The enum ids are 6 for LOOK_LR and 7 for LOOK_UD.
* The enum→hash table is at 0x9E2C580. 256 enums were named, and that list is kept in
  `re/decompiled/enum_hashes.json`.

`CControlMgr_GetMainPlayerControl` 0x1F18290 returns either &0xD7B2DE0 or a disabled
dummy at &0xD7B66F0. The camera caches it per frame in xmmword_ADB7198 as
`{CControl*, frameId}`. Live, it points to 0xD7B2DE0 (VERIFIED-live).

### Action layout

Each action is 0x160 bytes.

| offset | content |
|---|---|
| +0xD0 | value object `{u32, u32 nEntries, ptr → entries}` |
| | each entry: `{u32 source (0x00F000FF = none), float value}` |
| +0x110 | scale (object+0x40) |
| +0x115 / +0x116 / +0x118 | gating bytes |
| +0x128 | joaat hash |
| +0x158 | flags (bit 1 = active) |

### Getter (the inlined pattern)

```
value * scale                            if gating passes
fmaxf(-x, x)                             if global flag E63A810 & 0x20 (absolute value)
```

The 236 inlined copies that the user patched then clamp the result to ±1. **The camera
input readers do not clamp** (section 4).

Live (VERIFIED-live): the LOOK action values equal the pad's right-stick float exactly,
one frame later (for example pad −0.0186 gives LR = −0.0186). No curve or extra
deadzone is applied in the mapper.

---

## 4. Camera look input: `CamBeh_LookInput_Update` 0x1B80980

This runs on foot (VERIFIED-code and live).

### How the camera is built

The camera is a data-driven graph:

* Behaviours live in a pool at qword_AE76D78: 2050 slots of 0x960 bytes, each with
  owner at +0x58 and metadata at +0x48.
* They exchange values through a typed **parameter blackboard** that belongs to the
  camera. The list is at camera+480 (count at +476), and an entry's type id is at
  +0x18.

The look-input behaviour uses vtables 0xA2F9230, 0xA2F92D0 and 0xA2F9370. Its update is
at slot 9. `CamBeh_LookInput_RegisterPorts` 0x4C11A40 connects it to the parameters:

* param 58 receives meta+0x10, the MaxSpeeds struct;
* params 55 and 56 receive the X and Y ports (inst+0xB0 and +0xD0);
* param 60 receives the MAG port (inst+0x110);
* param 54 receives a third input, if one is configured.

### Update steps (VERIFIED-code)

1. `in = (-value(enum meta+0x30) * scale, -value(enum meta+0x34) * scale)`.
   There is no clamp. The enums are 6 (LR) and 7 (UD).
2. **Axis snap**, only if meta+0x3C = 1:
   * If |dir.y| > cos(meta+0x40 = 20°): `x *= 1 - t`, where
     `t = (|dir.y| - cos20) / (1 - cos20)`.
   * If |dir.x| > cos(meta+0x44 = 10°): `y *= 1 - t` (same form).
3. **Critically damped spring** on the vector, using k = meta+0x4C when the magnitude
   rises and meta+0x50 when it falls. Both are 0 live, so the spring is **off**.
4. Outputs: X → inst+0xC8, Y → inst+0xE8. These are the snapped values and can
   exceed 1.
5. `m = min(1, |in|)`. The curve tables are chosen by:
   * mode: B169068 (third person) or B1694B0 (first person);
   * response setting: dword_B16C160, or B16C164 if `sub_1B89890(1,1)` returns true.
     Value n = 1..3 selects the block at +336 + 232·(n−1); anything else selects the
     default block at +104.

   Then:

       curveA = segs(block+168)(m)
       curveB = segs(block+200)(m)
       MAG    = min(curveA + (curveB - curveA) * blend, m)

   MAG goes to inst+0x128. The blend comes from `Cam_LookAccelRamp` 0x591660 (§4.3).

### Segment evaluation (VERIFIED-code)

Each segment is 24 bytes: `{outStart, inStart, inEnd, outEnd, exp, invRange}`. Take the
first segment with inEnd ≥ m, then:

    out = clamp01( outStart + max(outEnd - outStart, 0) * ((m - inStart) * invRange)^exp )

### Live metadata of the look-input behaviours (VERIFIED-live)

Layout of the meta, class vtable 0xA2EA4D8:

* the embedded parser struct "d916e664" at +0x10, whose member names are confirmed by
  case-sensitive joaat: **MaxHeadingSpeed** at +0x1C, **MaxPitchSpeed** at +0x20,
  ? at +0x24, then 3 bools;
* enums at +0x30 / +0x34 / +0x38;
* snap fields at +0x3C / +0x40 / +0x44;
* exponent at +0x48;
* springs at +0x4C / +0x50.

| meta hash | MaxH | MaxP | snap | exp | used for |
|---|---|---|---|---|---|
| 0xB6EDBF71 / 0x7DEF1244 / 0xA628424D / 0x68B54D3D | 170 | 108 | on, 20°/10° | 1 | on-foot look (**the active one**, see §5) |
| 0xCF64EEB0 (aim variant, vtable 0xA2EA498) | 216 | 138 | on, 20°/10° | 1 | aiming (`CamBeh_AimLookInput_Update` 0x2C59BB0) |
| 0x8526295F | 140 | 60 | on | 1 | ? (vehicle / other camera, OPEN) |
| 0x0355B126 | 50 | 33 | off | 1 | ? |
| 0xD84B2E86 | 14 | 9 | off | 1 | ? |
| 0xA0A94D0A | 3 | 2 | off | 1 | ? |

### 4.1 Response-curve tables (VERIFIED-live)

Each block has seven curve slots (+8, +40, +72, +104, +136, +168, +200). The plain look
behaviour uses only +168 (A) and +200 (B). In every block A and B are almost the same:

* **A** = `0.7·(m/k)²` up to m = k, then `0.70 + 0.05·√((m−k)·(1/(1−k)))`. So A(1) = 0.75.
  k is 0.95 in the default, set2 and set3 blocks, and 0.9 in set1.
* **B** = `0.8·(m/0.9)²` up to 0.9, then `0.80 + 0.19·√((m−0.9)·10)`. So B(1) = 0.99.

The other slots (+8, +40, +72, +104, +136) are used by the aim variant. They differ per
setting:

* set1: power 1.25, almost linear;
* set2: power 1.5 with a knee at 0.85;
* set3: a very fast start;
* default: 1.25 below a knee at 0.6, then 1.5.

This looks like an in-game "response curve" option. The menu name is OPEN.

Live: dword_B16C160 = 1 (set1) and B16C164 = 0 (default block). The live on-foot MAG
matched **set1's curve A** exactly: `MAG = 0.7·(m/0.9)²` (VERIFIED-live; 923 frames, to
4 decimals, for example m = 0.590 gives 0.3007).

### 4.2 Calibration data explained

The stock calibration in `~/.config/mouse-pad-curve.json` fits
`rate ∝ x·min(A_set1(x), x)` with a deadzone near 0.01 well:

| stick | model | measured |
|---|---|---|
| 0.08 | 0.0004 | 0.0003 |
| 0.20 | 0.0082 | 0.0072 |
| 0.50 | 0.14 | 0.158 |
| 0.70 | 0.39 | 0.418 |
| 0.90 | 0.84 | 0.77 |

(INFERRED.) This suggests the deadzone slider was at 0 during that calibration. With
the current slider value of 4 (deadzone 0.206), that LUT no longer matches.

The patched calibration (`mouse-pad-curve.failed-20261128.json`) fits the same model
with deadzone 0.206 and scale 4 up to its peak at stick 0.6:

| stick | 0.28 | 0.32 | 0.36 | 0.40 | 0.50 |
|---|---|---|---|---|---|
| model | 0.027 | 0.099 | 0.24 | 0.48 | 0.75 |
| measured | 0.027 | 0.09 | 0.215 | 0.536 | 0.807 |

The drop after 0.6 is the video tracker losing lock, not the game (INFERRED).

### 4.3 Edge ramp from A to B (`Cam_LookAccelRamp` 0x591660)

VERIFIED-code. Tuning comes from B169068 floats [22..25] (B1694B0 in first person):

| tuning value | third person | first person |
|---|---|---|
| threshold | 0.925 | 0.90 |
| delay | 0.25 s | 0.25 s |
| ramp time | 0.275 s | 0.15 s |
| decay | 0.2 s | 0.2 s |

Behaviour:

* If m ≥ threshold, the state gate passes (state v63 ∈ {2, 4, 8}) and other ped
  conditions hold, then `hold += dt`. Once past the delay:
  `blend = min(1, ((hold − delay)/ramp)²)`.
* Otherwise blend decays by dt/decay.

**It never triggered in the live on-foot capture.** MAG stayed at exactly 0.75 for
m = 1. INFERRED: it is gated to particular states, probably armed or aiming. When it
does trigger, full-stick speed rises by 32% (0.75 → 0.99) about 0.25 to 0.5 s after the
stick reaches the edge.

---

## 5. Final integration: param 58, `CamParam_LookSpeed_Update` 0x472F830 and `_Apply` 0x4B97680

Param 58 has class vtable 0x9FB0C00. Its contributors are the MaxSpeeds structs.

### Apply (VERIFIED-code)

The pointers live in the param object (VERIFIED-live):

| field | points to |
|---|---|
| +0x38 | V |
| +0x40 | output |
| +0x60 | S |
| +0x68 | accel |
| +0x70 | decel |
| +0x78 | MAG |
| +0x84 / +0x88 | speedFrac H, P |

```
v1   = contributors[ count@+0xC - 1 ]          active MaxSpeeds struct
dt   = 1/30
if v1.bool@+0x1A:                              (1 live: speed tracking on)
    for (H, P): speedFrac moves toward MAG,
                at most dt*accel up and dt*decel down
    k = (speedFrac_H * dt, speedFrac_P * dt)
out(rad) = k * DtoR * S(vec2) * V(vec2) * (MaxHeadingSpeed, MaxPitchSpeed)
```

### Reversal brake (in 0x472F830, VERIFIED-code)

If `|V − V_prev| > min(2, dt·30·v1.f@+0x14 = 0.45)` and
`dot(norm V, norm V_prev) < −0.1`, then `speedFrac_{H,P} *= 1 − |norm V|_{x,y}`. A sharp
reversal therefore kills most of the speed on that axis, which then ramps back at
8.4/s.

### Live values (VERIFIED-live)

* **V = the active look-input's (X, Y)**, raw and not normalised. It equalled the
  look instance's outputs in 1205 of 1253 moving frames; the rest were aiming frames,
  which used the aim instance.
* S = 1.65.
* accel = 8.4/s, decel = 9.0/s.
* On-foot MaxSpeeds actually used: **170 / 108**. The measured heading rate divided by
  (speedFrac · S · Vx · 170) has median **1.0027** (IQR 1.000–1.015, n = 695). The
  pitch ratio confirms 108.
* Example, steady state: V = (0.5806, −0.1042), m = 0.5899, MAG = 0.3007, so
  model = 0.3007 × 1.65 × 0.5806 × 170 = 48.97 °/s. Measured: 48.97–49.07 °/s.
* speedFrac trailed MAG in 127 frames, which shows the slew limit at work.

### 5.1 Sensitivity sliders (VERIFIED-code and live)

The block at 0xC57EBF0 holds the profile sliders: six ints, all 14, with steps of 1/14
at 0xC57EC4C.

`CamBeh_SettingsModifier_Update` 0x1EE7AD0 (behaviour meta hash 0xC1530174) applies
three linear modifier entries, `value = min + (slider/14)·(max − min)`:

| entry type | min..max | current | goes to |
|---|---|---|---|
| 0 | 0.35..1.65 | **1.65** | S, param 57 (look-speed multiplier) |
| 4 | 0.40..4.20 | 4.2 | blackboard; accel = 2 × 4.2 = **8.4** |
| 5 | 0.50..1.50 | 1.5 | blackboard; decel = 6 × 1.5 = **9.0** |

So the look sensitivity, and the two sliders that scale the speed slew (which looks
like look acceleration), are **already at maximum**. The base factors 2 and 6 come from
the camera blackboard; their source is OPEN.

`Cam_SensitivityRangeMap` 0x1EE8AD0 is a piecewise-linear variant. It uses 0xC57EC38
(13, out of 20 at 0xC57EC40) or 0xC57EC3C (10, out of 10 at 0xC57EC48), for another
setting.

### 5.2 Formula for mouse-pad (on foot, current settings, VERIFIED-live)

    Vx = -LR*scale, Vy = -UD*scale      (after axis snap)
    m  = min(1, |V|)
    MAG(m) = min(0.7*(m/0.9)^2, m)                 for m <= 0.9
           = 0.7 + 0.05*sqrt((m-0.9)*10)           otherwise; 0.75 at m = 1
    speedFrac -> MAG   (+0.28 per frame up, -0.30 per frame down, reversal brake)
    heading deg/frame = speedFrac * 280.5 * Vx / 30
    pitch   deg/frame = speedFrac * 178.2 * Vy / 30

Sign: stick left (LR < 0) gives Vx > 0, which turns left. Stick down (UD > 0) gives
Vy < 0, which pitches down. The heading and pitch speeds are on different scales
(108/170 = 0.635). mouse-pad currently assumes 288/360 = 0.8.

### 5.3 Aiming: `CamBeh_AimLookInput_Update` 0x2C59BB0

VERIFIED-code (partial):

* MaxSpeeds are 216 / 138.
* MAG mixes three curves:
  `MAG = c8 − (c8 − ((c104 − c136)·rampBlend + c136)·zoomFactor)·assist`,
  then a `min(…, m)` cap and clamp to 1.
  * c8 is the curve at +8 (maximum 0.6).
  * c104 and c136 are the "slow" curves (maximum 0.225).
  * zoomFactor is a lerp of meta+0x54 and meta+0x58, both 0.75, by weapon zoom.
  * assist (v266) comes from aim-assist logic.
* Its own ramp uses B169068 [17..20] = threshold 0.975, delay 0.75 s, ramp 0.25 s,
  decay 0.2 s.

This is aim **slow-down / friction**: near targets, look speed blends toward curves
that top out at 0.225 instead of 0.6. Scopes and zoom go through zoomFactor; this was
not verified live.

---

## 6. The look patches: ±64 clamp and scale 4.0

* All 697 other actions have scale 1.0. Only LOOK_LR/UD are 4.0 (VERIFIED-live).
  Pad sources are at most 1 in magnitude, so the ±1 clamp never limits a scale-1
  action. Raising it is harmless for them.
* **The camera look readers do not clamp.** This covers 0x1B80980, 0x2C59BB0 and the
  free camera 0x46EA8F0 (VERIFIED-code). Scale 4 is what makes the camera faster. V
  carries the ×4 because the final multiply uses the raw vector.

  Prediction: removing the 658 clamp patches while keeping scale 4.0 would leave the
  on-foot camera speed unchanged (INFERRED; should be tested).
* The clamp patch does affect clamped LOOK consumers, which then see values up to
  ±4:
  * `GetLookInput_LR_negUD_Clamped` 0x1AE95B0;
  * lock-on targeting `PlayerTargeting_LockOnUpdate` 0x5F460D0, where `|LR| > 0.99`
    starts a target-switch ramp. With scale 4 and the clamp patch this triggers at
    about a quarter of the stick travel (INFERRED behaviour change);
  * any other clamped getter site.
* Turn rates with scale 4 (on foot, steady state):
  * |V| ≥ 1, which needs t ≥ 0.25 after deadzone (raw |stick| ≥ 0.40 at deadzone
    0.206): heading = 210.4·Vx °/s, linear, up to Vx = 4, i.e. **842 °/s**.
  * Below that: cubic, as in §5.2.
  * Stock full stick, for comparison: 0.75 × 280.5 = **210 °/s**.

---

## 7. Aim assist and targeting (partial)

* `PlayerTargeting_LockOnUpdate` 0x5F460D0 is a lock-on state machine (states 1..3)
  driven by a tuning block at unk_B168F20. It has 6 variants, each 0x428 bytes:
  3 targeting modes × {third person, first person}.
  * The mode comes from dword_A95EC60, falling back to dword_B16C15C. Live, B16C15C = 2
    and A95EC60 = −1, so mode 2 is used.
  * Under lock-on, turning scales with target distance:
    `lerp(T244, 1, (dist − T245)/(T246 − T245))`.
  * Full deflection (|LR| > 0.99) ramps toward switching or breaking the target:
    `T238 + (T239 − T238)·powf(ramp, T243)`.
  * (VERIFIED-code; the meaning of each field is INFERRED.)
* 0x5DEA1F0 (aim-target selection): any |LOOK_LR| > 1e-6 cancels a soft-lock or
  assist branch (VERIFIED-code).
* Aim slow-down curves: §5.3.
* **Detection:** read B16C15C (targeting mode). Live aim-assist state can be read
  from the aim-input instance (pool vtable 0xA2F8430), whose MAG is below c8 when
  assist is active (INFERRED).
* **How to disable:**
  * Pick the "Free Aim" targeting setting in the menu. Which index means free aim is
    OPEN; GTA V's order was 0 = full assist … 3 = free.
  * Or, by memory patch, zero the slow-down curves at block+104/+136 or the lock-on
    tuning.

---

## 8. Native mouse and keyboard

* `libSceMouse.prx` is listed as a needed module (DT_NEEDED and library id 0x13 'T'),
  but **no functions are imported from it**. The dynsym has no symbols for that
  library (VERIFIED, ELF dynamic table).
* `KbMouseDevice_Update_MouseAxesStubbed` 0x8411390, the RAGE keyboard/mouse device,
  emits mouse-axis events with sources 0x2000xx and 0x2001xx. Their value is
  `0.0 * x`, i.e. **always 0**. Mouse buttons and wheel (0x1008..0x100B) are reset to 0
  (VERIFIED-code). The mouse path is compiled out.
* **The keyboard does work** through libSceIme: `sceImeKeyboardOpen` (user 254,
  callback `ImeKeyboard_EventCallback` 0x840FB40) maintains a 256-key state. Key
  changes become mapper events with source 0x10KKxx (VERIFIED-code).

  OPEN: whether gameplay bindings include any keyboard keys. Even if they do, keys
  are digital and cannot provide analogue look.

Conclusion: there is **no native mouse path to enable**. Look must come through the
stick, or through memory patches.

---

## 9. Free camera (side note)

`FreeCam_UpdateInputChannels` 0x46EBD30 (vtable 0x9F1EF10, constructor 0x4736F90) is a
separate camera with six input channels. Its axis reader is `CamInput_ReadAxisBinding`
0x46EA8F0: `out += ±value·scale`, unclamped. Each channel does:

```
y      = sign(x)·|x|^exp
target = max·y
speed: linear acceleration/deceleration toward target
delta  = dt·speed
```

This matches the parser struct {InputMagPowerFactor (default 1.0), Acceleration (6),
Deceleration (6), ?} at descriptor 0xA60D084 (VERIFIED-code). It is not used for normal
gameplay.

---

## 10. Vehicles (OPEN)

The vehicle camera's look input was not captured live. Some candidate input metas have
different MaxSpeeds (140/60 and others). The same machinery applies: radial pad
deadzone, unclamped action × scale, snap, MAG curve, slew, then
`speedFrac·S·V·Max`.

Run `probe_look.py` while driving to read the real values. It prints the active
contributor's MaxSpeeds.

---

## 11. The downward drift and the bumps

1. **Per-axis deadzone compensation against a radial deadzone.** This is the most
   likely cause.

   `load_curve()` turns the calibration into a LUT whose first point is
   (turn 0 → stick 0.2). `stick_for()` therefore sends at least 0.2 on **any** axis
   with even a fraction of a count owed (MIN_COUNTS = 0.5).

   The game's deadzone works on the vector magnitude. Example: x = 0.60 with
   y = 0.20 (a stray half count) gives |r| = 0.632, so t = 0.536. The y share is
   0.536 × 0.20/0.632 = 0.17. With scale 4 that is Vy = 0.68, which is outside the 10°
   snap cone, and the pitch speed becomes large.

   A typical horizontal swipe drifts slightly downward, so this turns small downward
   motion into large downward camera motion. (Each piece is VERIFIED from the code on
   both sides; the combined effect is INFERRED.)
2. **Axis snapping** (VERIFIED-live) removes small off-axis components. Near-horizontal
   motion loses vertical, near-vertical loses horizontal, and behaviour jumps at the
   20°/10° edges. This works against fine diagonal aiming.
3. **The response is cubic below |V| = 1 and linear above it.** The LUT was measured
   with a different deadzone (§4.2), so the mapping is wrong at both ends.
4. **Slew limit and reversal brake.** Starting from rest takes about 3 frames
   (0.75/0.28) to reach full speed, and quick reversals lose speed. A one-frame "pay
   off what is owed" scheme therefore under-delivers on flicks and over-delivers when
   motion stops: the stick goes back to 0 but V × speedFrac has already been
   integrated.
5. **Sampling once per frame at 30 fps, at the start of the frame**, combined with
   jitter (Remote Play transport and mouse-pad's 1 ms tick). A held value can be read
   0 or 2 times, which doubles or drops a frame of motion.
6. **Camera auto-recentre / pitch return.** Several camera functions count time since
   the last look input (for example 0x1D324D0, camera+252). Without look input, the
   follow camera drifts back toward its default pitch, especially while moving
   (INFERRED, partly decoded). This is a game behaviour that looks like drift whenever
   the mouse is still.
7. Not a cause: the pad stage has no Y bias (§2.5). The learned deadzone is not used
   (§2.3).

---

## 12. Recommendations for mouse-pad

### A. In-game settings (no patching)

* **Deadzone slider → 0.** The deadzone goes from 0.206 to 0.01. That removes most of
  the deadzone handling and gives finer resolution: the per-byte step in t becomes
  0.0080 instead of 0.0099.
* Keep the sensitivity sliders at maximum (already the case). They give S = 1.65 and
  the fastest slew (8.4/s and 9/s).
* Targeting mode: free aim, to avoid lock-on and friction.
* Set the response-curve option to the most linear one (set1). It already appears to
  be set1 (B16C160 = 1).

### B. mouse-pad mapping using the verified model (keep scale 4, drop the LUT)

Each frame:

1. **Target rates.** From mouse counts, compute (ωh, ωp) in °/s. The calibration
   constant is °/count.
2. **Invert the camera, in 2-D.** Let `w = (ωh/280.5, ωp/178.2)` and assume steady
   state (speedFrac = MAG). Solve `g(r) = r·min(A(r), r) = |w|` for r (monotone),
   where `A(r) = 0.7(r/0.9)²` for r ≤ 0.9. Then:
   * if |w| ≥ 0.75, r ≥ 1 and V = w/0.75 (the linear region);
   * otherwise V = w·r/|w|.
3. **Compensate the slew.** Simulate the game's speedFrac:
   `sf ← approach(sf, MAG(V), 8.4·dt, 9·dt)`, plus the reversal-brake rule. Then scale
   V by MAG(V)/sf so that `sf·V` equals the target, capped at the largest V reachable
   (|V| ≤ scale). This recovers flicks and starts.
4. **Undo axis snapping, or avoid it.** For a direction within 20° of vertical (10° of
   horizontal), the game multiplies the minor component by (1 − t(θ)). This is
   monotone in the sent component, so solve numerically for the value to send.
   Alternatively patch snapping off (C3).
5. **Radial inverse deadzone.** t = V/scale, then
   `raw = t̂·(dz + (1 − dz)·|t|)` with dz = 0.01 (slider 0) or 0.206.
6. **Bytes.** `b = round(127.5 + 127·raw)`, clamped to 0..255. The game divides by 127,
   not 127.5.
7. **Dither the error in V space**, as a 2-D residue, not per axis.
8. **Timing.** Rather than one-frame holds, send a value that changes at most once per
   game frame and represents the average rate over that frame. Better still, close the
   loop (option D).

Choosing the scale. The linear region always starts at |V| = 1, which is about 210 °/s
of heading **for any scale**. Below that the response is cubic, and the scale cannot
change this; only the code patch in C5 can.

The scale sets two things:

* the fastest possible flick, 210.4·scale °/s of heading;
* the size of one byte step, which grows with scale. In the linear region it is
  about 6.7·scale/4 °/s of heading at deadzone 0.01. In the cubic region it is smaller
  near zero, but also grows with scale.

| scale | fastest heading | per byte, linear region (dz 0.01) |
|---|---|---|
| 2 | 421 °/s | about 3.3 °/s |
| 4 | 842 °/s | about 6.7 °/s |
| 8 | 1683 °/s | about 13.4 °/s |

Recommendation: use the smallest scale that still reaches the flick speed you want.
That is probably 3 to 4. Dither the remainder at 30 Hz.

### C. Optional data patches for a truly linear camera

Scale stays at 4; these replace or extend the 658 clamp fields.

1. **Revert the 658 clamp patches, keep scale 4.** This avoids side effects on
   lock-on and other clamped consumers (§6). Test it first: the camera should still be
   fast.
2. **Speed slew off.** Patch the modifier entries in behaviour metadata 0xC1530174:
   raise type 4's max from 4.2 and type 5's max from 1.5 to around 1e3. The metadata
   is in the heap: find it through the camera's behaviour pool, or by hash. This makes
   speedFrac follow MAG immediately and removes the start lag. The reversal brake
   remains, unless 0x472F830's dot-product test is patched.
3. **Axis snap off.** Set byte meta+0x3C to 0 in the input-behaviour metas: vtables
   0xA2EA4D8 / 0xA2EA498, enums 6/7. Find them through the pool vtables 0xA2F9xxx /
   0xA2F8430 at +0x48.
4. **Edge ramp off.** Set the static floats at 0xB1690C0 (0.925), 0xB169508 (0.90) and
   the aim value at 0xB1690AC (0.975) to 2.0. They are static .data, so the addresses
   do not change.
5. **Make the curve linear.** Rewrite the segments at block+168/+200 so that A(m) = m.
   This makes `MAG = m`, so `rate = |V|·Vx·K` for |V| < 1: quadratic instead of cubic.
   A fully linear response below |V| = 1 needs a code patch to the final
   `min(curve, m)` and to the curve in 0x1B80980, for example forcing MAG = 1 whenever
   |V| > 0. With C2 and C3, the camera is then exactly `rate = S·Max·V`.

### D. Best accuracy: closed loop through memory

mouse-pad already talks to ps5repl. Read the camera's applied rotation every frame: the
2-float rotation-delta output pointed to by param58+0x40, in radians per frame. See
`probe_look.py`, which finds it through the behaviour pool.

Accumulate it and compare with the mouse integral. Feed the error forward into the next
frame's V. This removes model errors, frame aliasing and deadzone or setting changes,
using read-only access.

Trade-offs: at most one frame of ps5repl latency, about 0.4 ms per read, which is fine
at 30 Hz. It depends on the probe finding the right camera, which may change in
vehicles or cutscenes.

### E. Injecting angles directly (not recommended without care)

Patching `CamParam_LookSpeed_Apply` 0x4B97680 to add an externally supplied delta, or
writing V and speedFrac every frame, bypasses the stick completely. The costs:

* writes to live code (swrite);
* a write every frame over the network, with jitter;
* behaviour on camera switches is unknown.

---

## 13. Open questions

1. What exactly is `sub_1B89890(1,1)`? It chooses between B16C160 and B16C164, i.e.
   which response setting applies. What are the in-game names of these settings and of
   the sliders at 0xC57EBF0?
2. Under what condition does the A→B ramp run on foot (states 2/4/8, and the ped
   check at component+2688)?
3. Vehicle and scope cameras: which input metadata (MaxSpeeds, snap, curves) is
   active? → Run `probe_look.py` while driving and aiming.
4. Where do the base slew factors 2 and 6 (blackboard 0x668 and 0x66C) come from?
5. The writer of param 58's V. The live value equals the active input's (X, Y), but the
   blend code path that writes it was not traced.
6. How exactly the aim variant combines its curves (the meaning of v266 and v514), and
   its interaction with lock-on.
7. Whether the learned deadzone ever becomes active (only if the override is negative)
   and whether the 0.25 default is reset on reconnect.
8. Auto-recentre and pitch-return logic: thresholds and timings.

---

## 14. Address index

| IDA addr | name (set in IDB) | what |
|---|---|---|
| 0x113C130 | Game_FrameUpdate | frame loop; calls the input update once per frame |
| 0x113DC80 | Input_FrameUpdate | pads, mapper and keyboard update |
| 0x840F780 | PadMgr_UpdateAll | IME keyboard, 4 pad slots, events |
| 0x84123B0 | PadSlot_Update_ReadState_Deadzone | scePadReadState, byte→float, radial deadzone |
| 0x840EF70 | Pad_AdaptiveDeadzoneLearner | histogram deadzone learner |
| 0x6F525F0 | PadMgr_Init | scePadInit/Open, initial deadzone from controller info |
| 0x8B7B20 | Pad_ApplyDeadzoneSettingForActivePlayer | deadzone slider → override |
| 0x8B95A0 | Pad_EmitInputEvents | axis/button events (0x30CCxx) |
| 0x8B8C80 | PlayerPad_LegacyUpdate_013Deadzone | CPad ints with a 0.13 deadzone |
| 0x840FA30 | Delegate_Invoke | event dispatch |
| 0x21DA0F0 | ioMapper_Update | mapper update |
| 0x1F18290 | CControlMgr_GetMainPlayerControl | CControl getter |
| 0x1B80980 | CamBeh_LookInput_Update | on-foot look input (snap, spring, curve, ramp) |
| 0x2C59BB0 | CamBeh_AimLookInput_Update | aiming look input (assist and zoom curves) |
| 0x4C11A40 | CamBeh_LookInput_RegisterPorts | connects the parameters |
| 0x591660 | Cam_LookAccelRamp | edge ramp |
| 0x472F830 | CamParam_LookSpeed_Update | reversal brake, then apply |
| 0x4B97680 | CamParam_LookSpeed_Apply | final rotation delta |
| 0x4B98640 | CamParam_LookSpeed_ApproachSpeeds | slew helper |
| 0x1EE7AD0 | CamBeh_SettingsModifier_Update | sensitivity sliders → S, accel, decel |
| 0x1EE8AD0 | Cam_SensitivityRangeMap | piecewise slider map |
| 0x5F460D0 | PlayerTargeting_LockOnUpdate | lock-on / aim assist |
| 0x1AE95B0 | GetLookInput_LR_negUD_Clamped | clamped look-pair helper |
| 0x8411390 | KbMouseDevice_Update_MouseAxesStubbed | mouse axes always 0 |
| 0x840FB40 | ImeKeyboard_EventCallback | keyboard state |
| 0x46EBD30 / 0x46EA8F0 / 0x46EA3A0 | FreeCam_* / CamInput_* | free camera |

| data | what |
|---|---|
| 0xD7B30A0 / 0xD7B30EC / 0xD7B30F0 | gameplay mapper, action count, action array |
| 0xD7B2DE0 (+0x2A90) | CControl and its enum→action table |
| 0x9E2C580 | enum → joaat table |
| 0xD7B3094 | deadzone slider (L, R), 0..10 |
| 0xE063630 + n·0x5C0 | pad slots |
| 0xADB7198 | per-frame cached camera CControl |
| 0xAE76D78 | camera behaviour pool |
| 0xB169068 / 0xB1694B0 | look tuning, third / first person (curves, ramp) |
| 0xB16C160 / 0xB16C164 | response setting indices |
| 0xB168F20 | lock-on / aim-assist tuning (6 × 0x428) |
| 0xB16C15C, 0xA95EC60 | targeting mode |
| 0xC57EBF0 | profile sliders (sensitivities, ints 0..14) |
| 0xE76885C | camera dt (1/30) |
| 0xE768854 | frame counter |
