; Grant of the story tools (GTA VI PPSA38500 v01.002.001), from the cheat-input handler.
;
; gta_gadgets.py writes this at CAVE and replaces the first instructions of the game's
; cheat-input handler (CHEAT_INPUT, a job the game runs every time it handles input) with a
; jmp to `wrap`. Armed (FLAG = 1), `wrap` adds one of each tool to the player's inventory
; the way pickups add items, stores each result and sets FLAG to 2, then runs the handler.
; This is where the Xbox mod VIper gives items. (Adding from the main loop or from a script
; command never returned.)
; Addresses are IDA addresses (image base 0); AT() makes every reference RIP-relative.
;
; Build: nasm -f bin gadget_grant.asm -o gadget_grant.bin

BITS 64
DEFAULT REL

CAVE        equ 0x8F6B100       ; unused space after the game's code
ORG CAVE
%define AT(x) ($$ + (x) - CAVE)

CHEAT_INPUT equ 0x6AAC730       ; void CheatInput(void); calls the cheat-character push with 'Y', 'X', 'A', ...
CHEAT_INPUT_REST equ CHEAT_INPUT + 6  ; after its first three instructions (push rbp; mov rbp, rsp; push r15)
INV_ADD     equ 0x36FC1E0       ; AddItemsByHash(int* out, query, u32 hash, i64 count, u32 reason, u8 flag)
ADD_REASON  equ 0xBC9403C8      ; the reason pickups add items with
PLAYER_PED  equ 0xDCDBCB0       ; CPed* of the player
PED_ENTITY  equ 0x9C            ; ped: entity id
PED_COMP38  equ 0x1ADFF60       ; component* (u32 entity id), as the pickup code looks it up
COMP_INV    equ 0x18            ; that component: the inventory
INV_QUERY2  equ 0x198           ; inventory: the object items are added through
FLAG        equ 0xDC86F00       ; writable, unused: 1 = armed, 3 = no player inventory, 0x10+n = adding tool n, 2 = done
RESULTS     equ 0xDC86F10       ; one u32 result per tool

; Adds one of tool %2 (item hash) as tool number %1. The hash is an immediate: the cave lies in
; the game's code pages, which are execute-only, so reading a data table from them faults.
%macro ADD_TOOL 2
    mov byte [AT(FLAG)], 0x10 + %1
    mov rdi, rsp                ; out
    mov rsi, r12                ; query
    mov edx, %2                 ; item hash
    mov ecx, 1                  ; count
    mov r8d, ADD_REASON
    xor r9d, r9d                ; flag
    call AT(INV_ADD)
    mov eax, [rsp]
    mov [AT(RESULTS) + 4 * %1], eax
%endmacro

wrap:
    cmp byte [AT(FLAG)], 1
    jne original                ; unarmed: exactly the original handler
    push r12                    ; 1 push after the return address: rsp 16-aligned
    sub rsp, 16                 ; `out` for the adds
    mov byte [AT(FLAG)], 3       ; stays 3 if there is no player inventory
    mov rax, [AT(PLAYER_PED)]
    test rax, rax
    jz .return
    mov edi, [rax + PED_ENTITY]
    call AT(PED_COMP38)
    test rax, rax
    jz .return
    mov rax, [rax + COMP_INV]
    test rax, rax
    jz .return
    mov r12, [rax + INV_QUERY2]
    test r12, r12
    jz .return
    ADD_TOOL 0, 0x80718941      ; tool_key_cloner
    ADD_TOOL 1, 0xB1A3C751      ; tool_slim_jim
    ADD_TOOL 2, 0x8642D967      ; tool_dyepack_jammer
    ADD_TOOL 3, 0x311B5B76      ; tool_tracker_jammer
    ADD_TOOL 4, 0x4585125A      ; tool_cutoff_tool
    ADD_TOOL 5, 0xEE916660      ; tool_snap_gun
    mov byte [AT(FLAG)], 2
.return:
    add rsp, 16
    pop r12
original:                       ; the handler's first instructions, then the rest of it
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(CHEAT_INPUT_REST)
