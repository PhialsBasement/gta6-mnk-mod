; No advanced trackers (GTA VI PPSA38500 v01.002.001).
;
; Trackers are vehicle custom items in the vehicle's "tracker" slot. The advanced kinds are
; "advanced_tracker", "advanced_tracker_alarm", "military_tracker" and "aircraft_tracker";
; "basic_tracker" is left alone. A vehicle's custom-item component keeps the fitted items (the
; definitions) at +776 (count +772); ADD_ITEM queues a definition to be fitted, REMOVE_ITEM
; queues a fitted item (by hash) to be taken off. Hooks:
; * ADD_ITEM (component*, definition*, ...): an advanced kind is not queued for fitting.
; * The GET_VEHICLE_CUSTOM_ITEM script command (vehicle, slot) -> item, which the scripts use
;   for their tracker logic: an advanced kind reads back as 0 (no item).
; * The vehicle HUD reader (sub_21FFB40, run every frame for the player's vehicle), right after
;   it loads the item in the tracker slot and before its flag test (READER_FLAG_TEST), and its
;   own advanced-tracker branch: an advanced kind is queued for removal with REMOVE_ITEM, then
;   the reader takes its no-item path. With the item gone, its behaviour (the pings) stops.
; A handler called with argc < 0 (the game's self-identification probe) runs unchanged.
; Addresses are IDA addresses (image base 0); AT() makes every reference RIP-relative.
;
; Build: nasm -f bin no_advanced_tracker.asm -o no_advanced_tracker.bin

BITS 64
DEFAULT REL

CAVE        equ 0x8F6B5F0       ; unused space after the game's code
ORG CAVE
%define AT(x) ($$ + (x) - CAVE)

ADD_ITEM    equ 0x805C550       ; queue a fit (component*, definition*, u8, u8, base)
REMOVE_ITEM equ 0x2D44E80       ; queue a removal (component*, u32 item hash, flag)
GET_ITEM    equ 0x6DB7E20       ; GET_VEHICLE_CUSTOM_ITEM handler (ctx*)
PROLOGUE_LEN equ 6              ; push rbp; mov rbp, rsp; push r15
CTX_RESULT  equ 0x08            ; native context: result pointer
CTX_ARGC    equ 0x10            ; native context: argc (negative = self-identification probe)
DEF_HASH    equ 28              ; item definition: its hash
ADVANCED_TRACKER equ 0xBCD8A25F ; joaat("advanced_tracker")
ADVANCED_ALARM equ 0x2147F71C   ; joaat("advanced_tracker_alarm")
MILITARY_TRACKER equ 0x6CFDDD3E ; joaat("military_tracker")
AIRCRAFT_TRACKER equ 0x499DEBEC ; joaat("aircraft_tracker"), what planes carry
ITEM_COMPONENT equ 0x69CB50     ; component* (u32 entity id): the vehicle's custom items
READER_NO_ITEM equ 0x220019E    ; HUD reader: its path for an empty tracker slot
READER_FLAG_OFF equ 0x22028A8   ; HUD reader: the flag-off path (shows the tracker icon)
READER_FLAG_ON equ 0x2202580    ; HUD reader: right after its flag test (the item switch)
READER_FLAG equ -0xF0           ; HUD reader: [rbp - 0xF0], the flag byte
READER_VEHICLE equ -0xC0        ; HUD reader: [rbp - 0xC0] = the vehicle
ENTITY_ID   equ 0x9C            ; entity: its id

; ZF set if %1 (a 32-bit register) is one of the advanced kinds.
%macro IS_ADVANCED 1
    cmp %1, ADVANCED_TRACKER
    je %%done
    cmp %1, ADVANCED_ALARM
    je %%done
    cmp %1, MILITARY_TRACKER
    je %%done
    cmp %1, AIRCRAFT_TRACKER
%%done:
%endmacro

; Entry points at fixed offsets: +0 from ADD_ITEM, +5 from GET_ITEM, +10 from the reader's
; advanced branch, +15 from the reader's flag test.
    jmp near add_wrap
    jmp near get_wrap
    jmp near remove_wrap
    jmp near check_wrap

add_wrap:
    test rsi, rsi
    jz add_original
    mov eax, [rsi + DEF_HASH]
    IS_ADVANCED eax
    jne add_original
    ret                         ; not queued
add_original:
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(ADD_ITEM + PROLOGUE_LEN)

get_wrap:
    cmp dword [rdi + CTX_ARGC], 0
    jl get_original
    push rbx                    ; 1 push after the return address: rsp 16-aligned
    mov rbx, rdi
    call get_original
    mov rax, [rbx + CTX_RESULT]
    test rax, rax
    jz .done
    mov ecx, [rax]
    IS_ADVANCED ecx
    jne .done
    mov qword [rax], 0          ; read back as no item
.done:
    pop rbx
    ret
get_original:
    push rbp
    mov rbp, rsp
    push r15
    jmp AT(GET_ITEM + PROLOGUE_LEN)

; Replaces the reader's flag test (cmp byte [rbp + READER_FLAG], 0; jz READER_FLAG_OFF);
; eax = the item in the tracker slot.
check_wrap:
    IS_ADVANCED eax
    je remove_wrap
    cmp byte [rbp + READER_FLAG], 0
    je AT(READER_FLAG_OFF)
    jmp AT(READER_FLAG_ON)

; Inside the reader's frame (rsp 16-aligned); eax = the advanced item to remove.
remove_wrap:
    push rcx                    ; the reader's live caller-saved registers, then the item:
    push rdx                    ; 10 pushes keep rsp 16-aligned for the calls
    push rsi
    push rdi
    push r8
    push r9
    push r10
    push r11
    push rax
    push rax                    ; [rsp] = the item
    mov rax, [rbp + READER_VEHICLE]
    mov edi, [rax + ENTITY_ID]
    call AT(ITEM_COMPONENT)
    test rax, rax
    jz .restore
    mov rdi, rax
    mov esi, [rsp]
    xor edx, edx
    call AT(REMOVE_ITEM)
.restore:
    pop rax
    pop rax
    pop r11
    pop r10
    pop r9
    pop r8
    pop rdi
    pop rsi
    pop rdx
    pop rcx
    xor eax, eax                ; the slot is empty now
    jmp AT(READER_NO_ITEM)
