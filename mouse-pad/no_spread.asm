; No weapon spread for the player (GTA VI PPSA38500 v01.002.001).
;
; A shot's spread is base + (RecoilAccuracyMax - base) * bloom, where base comes from
; AccuracySpread and bloom is the weapon's accumulated recoil. WEAPON_UPDATE (ped*) works
; it out for a ped's weapon through two getters, which apply the game's modifiers.
; Three hooks, each a jmp over its function's first instructions (push rbp; mov rbp, rsp;
; push r15):
; * WEAPON_UPDATE -> fire_wrap: for the player's ped, sets FLAG for the duration of the call.
; * SPREAD_GET and RECOIL_MAX_GET -> zero_wrap_*: while FLAG is set they return 0.0, so the
;   player's spread is 0 at any bloom. Other peds keep theirs.
; Addresses are IDA addresses (image base 0); AT() makes every reference RIP-relative.
;
; Build: nasm -f bin no_spread.asm -o no_spread.bin

BITS 64
DEFAULT REL

CAVE        equ 0x8F6B400       ; unused space after the game's code
ORG CAVE
%define AT(x) ($$ + (x) - CAVE)

WEAPON_UPDATE  equ 0x26F3AE0    ; (ped*, low 4 bits tagged): works out the ped's weapon spread
SPREAD_GET     equ 0x26F5310    ; float AccuracySpread(weapon) with modifiers
RECOIL_MAX_GET equ 0x26F54D0    ; float RecoilAccuracyMax(weapon) with modifiers
PROLOGUE_LEN   equ 6            ; push rbp; mov rbp, rsp; push r15
PLAYER_PED     equ 0xDCDBCB0    ; CPed* of the player
FLAG           equ 0xDC86F40    ; writable, unused: 1 while the player's weapon is worked out

; Entry points at fixed offsets, so the hooks need no label addresses: +0, +5, +10.
    jmp near fire_wrap          ; from WEAPON_UPDATE
    jmp near zero_wrap_spread   ; from SPREAD_GET
    jmp near zero_wrap_recoil_max  ; from RECOIL_MAX_GET

fire_wrap:
    mov rax, rdi
    and rax, -16                ; the game masks the tag bits off too
    cmp rax, [AT(PLAYER_PED)]
    jne fire_original
    push rbx                    ; rsp 16-aligned for the call
    mov byte [AT(FLAG)], 1
    call fire_original
    mov byte [AT(FLAG)], 0
    pop rbx
    ret
fire_original:
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(WEAPON_UPDATE + PROLOGUE_LEN)

zero_wrap_spread:
    cmp byte [AT(FLAG)], 1
    jne spread_original
    vxorps xmm0, xmm0, xmm0
    ret
spread_original:
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(SPREAD_GET + PROLOGUE_LEN)

zero_wrap_recoil_max:
    cmp byte [AT(FLAG)], 1
    jne recoil_max_original
    vxorps xmm0, xmm0, xmm0
    ret
recoil_max_original:
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(RECOIL_MAX_GET + PROLOGUE_LEN)
