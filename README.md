# gta6-mnk-mod

Mouse and keyboard for GTA VI on a jailbroken PS5 played through chiaki-ng Remote Play,
plus game patches for mouse-like aiming and F-key cheats. Target: PPSA38500 v01.002.001.
A port to the Xbox emulators is planned: addresses will differ there, but
`notes/input_pipeline.md` describes what to look for.

## How it works

* `mouse-pad/mouse-pad.py` turns keyboard and mouse into a virtual DualSense (Linux uhid)
  that chiaki-ng sends to the PS5.
* `ps5repl/` is a PS5 payload that reads and writes the game's memory over TCP 9890. Through
  it mouse-pad reads the vehicle and menu state, keeps the game patches applied
  (`notes/PATCHES.md`), and toggles cheats.

## Layout

| Path | Contents |
|---|---|
| `mouse-pad/` | the bridge and its modules: `look_model` / `look_sender` (mouse to stick), `gta_gamestate`, `gta_patches`, `gta_tuning`, `gta_weather`, `gta_fps`, `gta_closefix`, `gta_cheats`, `gta_health`, `gta_nospread`, `gta_trackers`, `gta_gadgets`, and their tests (`test_*.py`) |
| `data/` | clamp patch list, cheat files |
| `ps5repl/` | payload source (`make` needs the ps5-payload-sdk in `~/.local/opt`) |
| `notes/` | `PATCHES.md` (what is patched and why), `input_pipeline.md` (how stick input becomes camera motion) |
| `tools/` | test and probe scripts, e.g. `probe_look.py`, `cheat_integrity.py`, `repl.py` |
| `backup/` | earlier mouse-pad versions |

`~/.local/bin` holds symlinks to the scripts in `mouse-pad/`. The scripts find `data/`
relative to the project, through their real path.

## Setup

1. Get the payload: download `ps5repl.elf` from the latest GitHub release, or build it
   with `cd ps5repl && make`. Upload it with Payload Manager, which runs on the PS5 at
   port 8084:
   ```
   curl -X POST -H 'X-PLDMGR-Request: 1' -H 'Content-Type: application/octet-stream' \
        --data-binary @ps5repl.elf \
        'http://<ps5>:8084/manage:upload?filename=ps5repl.elf&mode=replace'
   ```
   Launch it from Payload Manager. A new instance replaces a running one. Do not run
   CheatRunner at the same time: two tools patching the same game get in each other's
   way.
2. Set the in-game options below.
3. Tell the scripts where the PS5 is: `export PS5_HOST=<ps5 ip>`. The default is the
   author's LAN address.
4. Run `mouse-pad.py` and press F10 to take control. In chiaki-ng, pick the
   "mouse-pad DualSense". `--speed` sets the sensitivity: the mouse counts per second that
   turn the camera at its fastest (default 16000; lower is faster). `--fps` unlocks the
   frame rate (default 60; `--fps 0` leaves the stock 30).

## How the mouse becomes camera motion

`look_model` is the game's stick-to-turn-rate pipeline, taken from its code and checked
against the running game (`notes/input_pipeline.md`): byte decode, radial deadzone, look
scale, response curve, turn speeds. `look_sender` uses its exact inverse. Every
millisecond it sends the stick value whose turn rate equals the mouse's average speed over
the last game frame (1/30 s). The game reads the stick once per frame, at a moment we
cannot see, so each read gets exactly one frame of mouse motion: no doubled or dropped
frames. Stick bytes are rounded up or down at random so that each read's expected turn
rate is exact. The same degrees per mouse count apply on both axes and while aiming.

## In-game settings (required for the look model)

`look_model` assumes these settings. With others the mouse turns too fast or too slow,
or not in proportion to the mouse.

| Setting | Value | Why |
|---|---|---|
| Right stick deadzone | **0** | The game's deadzone becomes 0.01 (0.206 at the default 4), which the model uses. |
| Sensitivity sliders | **maximum** (all at 14 of 14) | They set the camera speed multiplier (S = 1.65) in the model. |
| Targeting / aim mode | **Free aim** | Assisted modes slow the camera near targets, which the model cannot predict. |
| Response curve | **default** | Its curves (on foot `0.7(m/0.9)^2`, aiming `0.6 m^1.25`) are in the model. |
| Invert look | **off** | Use `--invert-y` instead. |

## Keys

* F10: take or release control. Ctrl+Alt+Backspace always releases.
* `[` / `]`: mouse slower / faster by 10%. Prints the `--speed` to keep.
* X: gentle input.
* Numpad: flight stick. 8 / 5 / 4 / 6 move the left stick, 7 / 9 yaw, 1 / 3 are
  D-pad left / right, and **0 fires** (R1, which shoots from every vehicle, aircraft
  included).
* F11, F2-F4, F6-F9, Insert and PgDn: cheats. Each one shows a PS5 notification.
  * F11: Unlimited Health (the mod's own: your health never goes down, one-shots
    included; it can only rise)
  * F2: Unlimited Stamina
  * F3: Max Relationship
  * F4: Clear Wanted Level
  * F6: Infinite Ammo
  * F7: Max Criminal Profile
  * F8: No Money Decrease
  * F9: No Money Confiscation
  * Insert: No Weapon Spread (the mod's own: your shots go where the reticle points, at any
    bloom; other characters keep their spread)
  * PgDn: No Advanced Trackers (the mod's own: advanced, alarm, military and aircraft
    trackers are never fitted and are taken off any vehicle you use, so they stop pinging;
    basic trackers stay)

  Turn cheats on once you are in the world, not during a load.
* `gta_gadgets.py grant` (not a key; run it in the world): adds the story tools to the
  inventory: key cloner, slim jim, dye pack jammer, tracker jammer, cut-off tool and snap
  gun. Save afterwards to keep them.
* The rest of the layout follows GTA V's PC defaults. See `GLOBAL` and `VEHICLE` in
  `mouse-pad.py`.

## Credits

* Cheat files in `data/cheats` are community CheatRunner cheats by **ChawalAndDeigh**
  (`chawalanddeigh.json`) and **TeeKay87** (`teekay87.json`), used unchanged.
  `gta_cheats.py` only applies them safely.
* `ps5repl`'s page-table write is adapted from CheatRunner (`cr_mdbg.c`, GPL-3.0).
* The frame-rate unlock (`gta_fps.py`) and the close-game fix (`gta_closefix.py`) are
  ported from **HSgod**'s GTA VI FPS unlocker (https://github.com/HSgod/ps5-fpsunlocker-gta6);
  the close-game hang's root cause was found by **Eizovoid**.
* The weather fix (`gta_weather.py`) is VI-Patch's (https://github.com/ZiZc3/VI-Patch):
  weather code by **idarius**, in-game month fix by **ZiZc3**, moved to a different
  address so it does not collide with the cheats.

## License

GPL-3.0 (see `LICENSE`). The payload contains code adapted from CheatRunner, which is
GPL-3.0.
