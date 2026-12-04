; Unlimited health for the player, lethal hits included (GTA VI PPSA38500 v01.002.001).
;
; A health pool keeps its current value at +0x50 (float, the sum of its obfuscated
; segments). Two hooks, each a jmp over its function's first instructions:
; * HEALTH_ADD (pool*, ?, float delta): for the player's pool a negative delta is dropped.
; * HEALTH_SET (pool*, ?, float value): for the player's pool a value below the current
;   one (0 included) is dropped.
; A pool already at 0 or not finite is left to the game, so death still plays out.
; is_player_health, at the cave's start, is ChawalAndDeigh's check from their Unlimited
; Health cheat, byte for byte.
; Addresses are IDA addresses (image base 0); AT() makes every reference RIP-relative.
;
; Build: nasm -f bin god_health.asm -o god_health.bin

BITS 64
DEFAULT REL

CAVE        equ 0x8F69300       ; the community health cheat's own space
ORG CAVE
%define AT(x) ($$ + (x) - CAVE)

HEALTH_ADD     equ 0x1FFB4C0    ; prologue: push rbp; mov rbp, rsp; push r15
HEALTH_SET     equ 0x1FFA050    ; prologue: push rbp; mov rbp, rsp; push r14
PROLOGUE_LEN   equ 6
PLAYER_PED     equ 0xDCDBCB0    ; CPed* of the player
ENTITY_POOL    equ 0xE76FD98    ; pool the ped's handle at +0x9C indexes
CURRENT        equ 0x50         ; pool: current health (float)
FLOAT_INF      equ 0x7F800000   ; bit pattern; positive finite floats are below it
ENTRY_OFFSET   equ 0xE0         ; hook entry slots, after is_player_health

; ZF=1 if rdi is the player's health pool. Clobbers rax, rcx, rdx, r8, r9.
is_player_health:
    mov r9, [AT(PLAYER_PED)]
    test r9, r9
    jz .no
    mov r8, [r9 + 0x20]
    test r8, r8
    jz .no
    mov r8d, [r8 + 0x21C]       ; model hash: one of the two player models
    cmp r8d, 0xAE2449EF
    je .model_ok
    cmp r8d, 0xE472B687
    jne .no
.model_ok:
    mov ecx, [r9 + 0x9C]
    mov eax, ecx
    and eax, 0x3E0000
    cmp eax, 0x60000
    jne .no
    lea rdx, [AT(ENTITY_POOL)]
    mov eax, [rdx + 0x14]
    test eax, eax
    jz .no
    movzx r8d, byte [rdx + 0x4D]
    cmp r8d, 0xFF
    je .no
    and ecx, 0x1FFFF
    imul ecx, eax
    add ecx, r8d
    mov rax, [rdx + 0x20]
    test rax, rax
    jz .no
    movzx eax, word [rax + rcx*2]
    cmp eax, 0xFFFF
    je .no
    mov rdx, [rdx + 0x30]
    test rdx, rdx
    jz .no
    shl r8d, 4
    cmp qword [rdx + r8 + 8], 0
    je .no
    cmp qword [rdx + r8], 0
    je .no
    imul rax, [rdx + r8 + 8]
    add rax, [rdx + r8]
    test rax, rax
    jz .no
    mov rax, [rax + 0x20]
    test rax, rax
    jz .no
    cmp r9, [AT(PLAYER_PED)]
    jne .no
    cmp rdi, [rax + 0x68]
    ret
.no:
    xor eax, eax
    inc eax                     ; ZF=0
    ret

; Entry points at fixed offsets, so the hooks need no label addresses: +0xE0, +0xE5.
    times ENTRY_OFFSET - ($ - $$) int3
    jmp near add_wrap           ; from HEALTH_ADD
    jmp near set_wrap           ; from HEALTH_SET

; Saves the registers is_player_health clobbers; they may carry arguments.
%macro SAVE 0
    push rax
    push rcx
    push rdx
    push r8
    push r9
%endmacro
%macro RESTORE 0
    pop r9
    pop r8
    pop rdx
    pop rcx
    pop rax
%endmacro

; Jumps to %1 unless the pool's current health is above 0 and finite.
%macro REQUIRE_ALIVE 1
    mov eax, [rdi + CURRENT]
    test eax, eax
    jle %1
    cmp eax, FLOAT_INF
    jae %1
%endmacro

add_wrap:
    SAVE
    REQUIRE_ALIVE add_pass
    vmovd ecx, xmm0
    test ecx, ecx
    jns add_pass                ; delta is +0 or more (sign bit clear)
    call is_player_health
    jne add_pass
    RESTORE
    ret
add_pass:
    RESTORE
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(HEALTH_ADD + PROLOGUE_LEN)

set_wrap:
    SAVE
    REQUIRE_ALIVE set_pass
    vucomiss xmm0, [rdi + CURRENT]
    jae set_pass                ; new value is not below the current one
    call is_player_health
    jne set_pass
    RESTORE
    ret
set_pass:
    RESTORE
    push rbp
    mov rbp, rsp
    push r14
    jmp AT(HEALTH_SET + PROLOGUE_LEN)
