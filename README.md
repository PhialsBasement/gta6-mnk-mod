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
| `mouse-pad/` | the bridge and its modules (`gta_gamestate`, `gta_patches`, `gta_tuning`, `gta_cheats`), and the calibrator |
| `data/` | clamp patch list, cheat files, reference aim curve |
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
2. Copy the aim curve into place: `cp data/mouse-pad-curve.json ~/.config/`
3. Set the in-game options below.
4. Tell the scripts where the PS5 is: `export PS5_HOST=<ps5 ip>`. The default is the
   author's LAN address.
5. Run `mouse-pad.py --speed 16000` and press F10 to take control. In chiaki-ng, pick
   the "mouse-pad DualSense".

## In-game settings (required for the aim curve)

The curve in `data/mouse-pad-curve.json` was measured with these settings. With other
settings the mouse is no longer linear: small motions jump, or the vertical axis kicks.

| Setting | Value | Why |
|---|---|---|
| Right stick deadzone | **0** | The game's deadzone becomes 0.01 (0.206 at the default 4). The curve assumes 0, and the game's deadzone is radial, so a larger one makes vertical jitter during horizontal swipes. |
| Sensitivity sliders | **maximum** (all at 14 of 14) | They set the camera speed (S = 1.65) the curve was measured at. |
| Targeting / aim mode | **Free aim** | Assisted modes add lock-on and aim slowdown near targets. |
| Response curve | **default** | The curve was measured on it. |
| Invert look | **off** | Use `--invert-y` instead. |

Recalibrating with `mouse-pad-calibrate.py` only works with the game patches **off**.
With look scale 4 the camera turns faster than its video tracker can follow, so above
~0.6 stick the readings fall instead of rising, and the curve comes out wrong.

## Keys

* F10: take or release control. Ctrl+Alt+Backspace always releases.
* `[` / `]`: mouse slower / faster by 10%. Prints the `--speed` to keep.
* X: gentle input.
* Numpad: flight stick. 8 / 5 / 4 / 6 move the left stick, 7 / 9 yaw, 1 / 3 are
  D-pad left / right, and **0 fires** (R1, which shoots from every vehicle, aircraft
  included).
* F1-F4 and F6-F9: cheats. Each one shows a PS5 notification.
  * F1: Unlimited Health
  * F2: Unlimited Stamina
  * F3: Max Relationship
  * F4: Clear Wanted Level
  * F6: Infinite Ammo
  * F7: Max Criminal Profile
  * F8: No Money Decrease
  * F9: No Money Confiscation

  Turn cheats on once you are in the world, not during a load.
* The rest of the layout follows GTA V's PC defaults. See `GLOBAL` and `VEHICLE` in
  `mouse-pad.py`.

## Credits

* Cheat files in `data/cheats` are community CheatRunner cheats by **ChawalAndDeigh**
  (`chawalanddeigh.json`) and **TeeKay87** (`teekay87.json`), used unchanged.
  `gta_cheats.py` only applies them safely.
* `ps5repl`'s page-table write is adapted from CheatRunner (`cr_mdbg.c`, GPL-3.0).

## License

GPL-3.0 (see `LICENSE`). The payload contains code adapted from CheatRunner, which is
GPL-3.0.
