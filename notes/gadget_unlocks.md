# GTA VI (PS5, PPSA38500 v01.002.001): story gadgets, partial findings

This investigation was stopped early, because the main session took over the add-item
work. Only the parts below were done.

Addresses are IDA offsets (image base 0). A live address is 0x400000 + the IDA address.
Heap addresses are from one session only.

Tags: **VERIFIED-code** (decompiled), **VERIFIED-live** (read-only ps5repl read),
**INFERRED**, **OPEN**.

## 1. The gadgets are inventory items of type "tool"

All four are item definitions in the item-definition registry. Their type hash is
0xF5E1198B = joaat("tool"). (VERIFIED-live: registry dump, see section 2.)

| item name | joaat | registry index (this session) |
|---|---|---|
| TOOL_KEY_CLONER | 0x80718941 | 13758 |
| TOOL_SLIM_JIM | 0xB1A3C751 | 18945 |
| TOOL_DYEPACK_JAMMER | 0x8642D967 | 14373 |
| TOOL_TRACKER_JAMMER | 0x311B5B76 | 5302 |

* There is only one tracker-jammer *tool*. The other jammers are vehicle mods (type
  0x7A5E4819, "vehiclemod"): VEHICLEMOD_BASIC_JAMMER 0xC17859F6 and
  VEHICLEMOD_ADVANCED_JAMMER 0xC14F973C. The vehicle trackers are VEHICLEMOD_BASIC_TRACKER
  0x2AD1965B, VEHICLEMOD_ADVANCED_TRACKER 0x2650B00F, VEHICLEMOD_INTEGRATED_TRACKER
  0x24532939 and VEHICLEMOD_MILITARY_TRACKER 0xAC17B5F3. Whether "mid-tier tracker jammer"
  means a vehicle mod is **OPEN**.
* The name UNLOCK_TOOL_DYEPACK_JAMMER (0x621963CA) exists in the game's hash-name table, but
  it is **not** in the item registry (VERIFIED-live). The other UNLOCK_* names (310 of them,
  for example UNLOCK_RANDY_TIER_2, UNLOCK_CHEAT_*) are also absent from the registry, so
  they belong to a separate unlock system.
* None of these hashes appears as a constant anywhere in the eboot. A byte search for each
  u32 found no hits (VERIFIED-code), so the gadgets are driven by data and scripts only.
* All 28 type-"tool" items: TOOL_IMMOBILIZER_BYPASS, TOOL_PARACHUTE_BACKPACK,
  TOOL_LURE_* (7), TOOL_BOLT_CUTTERS, TOOL_PLATE_CHANGER, TOOL_TRACKER_JAMMER,
  TOOL_CUTOFF_TOOL, TOOL_LOCKPICK, TOOL_CROWBAR, TOOL_KEY_CLONER, TOOL_DYEPACK_JAMMER,
  TOOL_RELAY_BOX, TOOL_CABLE_TIE, TOOL_SLIM_JIM, TOOL_SCREWDRIVER, TOOL_POLICE_SCANNER,
  TOOL_USB_DRIVE, TOOL_MOBILE_PHONE, TOOL_SNAP_GUN, and WEAPONMOD_TOOL_EXTINGUISHER_NOZZLE_01..04.

The English text labels are in /mnt/gta6x/agents/lead/english_full.tsv, table
0000019be010.bin:

| hash | text |
|---|---|
| 6f394572 | "Key Cloner" |
| 895b974a | "Slim Jim" |
| 12c1ac80 | "Dye Pack Jammer" |
| 2938eb22 | "Use Tracker Jammer" |

## 2. Item-definition registry on PS5

* `ItemDefRegistry_FindByHash(registry, u32 hash)` = **0x2D37AB0** (VERIFIED-code; renamed
  in the IDB).
  * It does a binary search over the entries at `registry+0x58`. Each entry is 0x68 bytes,
    sorted by the u32 hash at entry+0. The u16 count is at `registry+0x60`.
  * It returns `entry+8` (the "record").
  * It hides the same three weapons as viper (0x86C4F67D, 0x06210773, 0x38586BE1) when
    `dword_E0663F8 & 0x40000` is set.
* Registry global: `g_ItemDefRegistry` = **[0xDCEDB10]**, live address 0xE0EDB10
  (VERIFIED-code, used by sub_1ADA980 and sub_20CD670 as well).
* VERIFIED-live, this session:
  * The registry was at 0x804212C6050, the entry array at 0x8042134A9D0, with a count of
    27114.
  * Entry layout:
    * +0x00: u32 hash
    * +0x08: ptr. This is the same for every item of one type (it is the type/class
      descriptor).
    * +0x10: u32 hash again. This is record+8, matching viper's ITEMDEF_REC_HASH.
    * +0x14: u32 sub-hash
    * +0x18: u32 type. This is record+0x10, matching viper's ITEMDEF_REC_TYPE.
    * +0x38 / +0x48: {ptr, u16 count, u16 cap} arrays
  * The type-"tool" items have type descriptor 0x804212BB340.
* Item type counts, with names where joaat matched:

  | type | count |
  |---|---|
  | vehiclemod | 14401 |
  | clothing | 4859 |
  | cosmetic | 1452 |
  | commodity | 689 |
  | fee | 598 |
  | collectible | 587 |
  | document | 175 |
  | weapon | 131 |
  | consumable | 83 |
  | phone_mod | 63 |
  | property | 41 |
  | container | 30 |
  | tool | 28 |
  | ammo | 28 |
  | currency | 4 |
  | accessory | 1 |
  | character | 1 |

  Several other types are not named.

### A side find: the game's hash→name table

* A swiss-table style map at about 0x1000000000 to 0x1000220000 (heap, this session) maps a
  u32 joaat to its name string. Each group is 16 control bytes followed by 16 slots of
  {u32 hash, u32 0, u64 char*}.
* It holds 33,260 names. 33,205 of them match their joaat (VERIFIED-live).
* That table gave the item names above. The dump is in /tmp/gadget_re/hashnames.tsv
  (temporary).

## 3. Inventory functions on PS5 (partial)

* `Inventory_Get(u32 entityId)` = **0x396CC0** (VERIFIED-code; renamed). The
  REMOVE_WEAPON_FROM_PED handler calls it with `ped+0x9C` (the entity id).
  * If it returns null, the handler calls `sub_1FDCDE0(qword_D79FF48, ped, ped+0xC0, 0x20019, 1,1,1,1,5)`
    and calls `Inventory_Get` again (INFERRED: this creates the inventory).
* REMOVE_WEAPON_FROM_PED (hash 0xFF803F19DF75E777) handler = 0x6D84990. The function was
  created in the IDB, because IDA had not defined the native handlers as functions.
  * It removes through `sub_16CE410(inv+0x10, defHash, req)`. The req is
    `{u64 0x300000002, ..., word 0x101 at +0x0D, xmm xmmword_9AB17C0 at +0x20}`.
  * Note: the inventory sub-object here is `inv+0x10`, not viper's Xbox QUERY 0x190.
* PS5 native handlers keep the Xbox self-identification: on argcount < 0 they run
  `movabs rcx, <64-bit native hash>; mov [rax], rcx`. A byte search for `48 B9 <hash>` finds
  any handler (VERIFIED-code, 3 natives found this way).

## 4. The grant (VERIFIED-live)

* The add-item function is **`AddItemsByHash` = 0x36FC1E0**:
  `(int* outTxn, query, u32 hash, i64 count, u32 reason, u8 flag)`. The query is
  `*(Inventory + 0x198)`, and the inventory is `*(sub_1ADFF60(ped+0x9C) + 0x18)`. The pickup
  code adds non-weapon items this way, with reason 0xBC9403C8 and flag 0. Tool items work
  through it too.
* `mouse-pad/gadget_grant.asm` runs the six adds once from the cheat-input handler
  (0x6AAC730, found by its calls with 'Y', 'X', 'A', ...). Each add returned a transaction id
  and the tools were in the inventory.
* Pitfall: PS5 code pages are execute-only. A cave in them must not read data from itself:
  a table of hashes there faulted (SIGSEGV) on the first read. Hashes are now immediates, and
  `test_gadgets.py` rejects any RIP-relative read or `lea` into the code pages.
  `ps5repl watch <addr> n` reports such a fault: its registers and stack.

## 5. Not done (OPEN)

* The unlock proposal and the story-consistency check (questions 3 to 5) were not done.
