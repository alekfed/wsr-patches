# clang -target i386-linux-gnu -c assets/charts.s -o charts.o
# Each section is installed at the VA in its name. No linker needed.
.intel_syntax noprefix
.macro branch opcode, dest, origin
    .byte \opcode
    .long \dest - (.-\origin) - 4
.endm
.section .chart6179c2,"ax"
rect:
    # Preserve the two original absolute operands at 6179c9 and 6179d4.
    branch 0xe8, 0x6bf0fb-0x6179c2, rect
    .byte 0x8b, 0x05
    .long 0x6c3568
    push eax
    push dword ptr [esp+8]  # control ID encodes brush
    nop
    mov edx, 0x6c8d6c
    branch 0xe8, 0x6bf0c0-0x6179c2, rect
    push 0
    # Each push moves ESP down four bytes while the next source moves up four.
    push dword ptr [esp+20] # x
    push dword ptr [esp+28] # y
    push dword ptr [esp+36] # width
    push dword ptr [esp+44] # height
    push 0
    push 0
    push 0
    mov eax, 5             # empty static label
    branch 0xe8, 0x6bae11-0x6179c2, rect
    ret 20

.section .chart617a4b,"ax"
brush:
    cmp eax, 0x3000
    jb original
    cmp eax, 0x3013
    ja original
    sub eax, 0x3000
    push eax
    branch 0xe9, 0x6156d9-0x617a4b, brush
original:
    branch 0xe8, 0x6bc01a-0x617a4b, brush
    branch 0xe9, 0x61567e-0x617a4b, brush
gap:
    mov dword ptr [ebp-0xcc], -1
    branch 0xe9, 0x617b31-0x617a4b, brush

.section .chart6c2b48,"ax"
candle:
    # Screen Y increases downward. Reuse the old tick width for previous Y.
    mov eax, [ebp-0x144]
    mov edx, [ebp-0xcc]
    mov [ebp-0xcc], eax
    cmp edx, -1
    cmove edx, eax
    mov ecx, 0x300e
    cmp eax, edx
    je flat
    mov ecx, 0x300a
    jb rising
    mov ecx, 0x300c
    xchg eax, edx
rising:
    sub edx, eax
    inc edx
    jmp body
flat:
    mov edx, 2
body:
    mov ebx, [ebp-0xb4]
    mov esi, [ebp-0xc8]
    shr esi, 1
    add ebx, esi
    # Stage body arguments beneath the wick arguments.
    push edx
    lea edi, [esi*2+1]
    push edi
    push eax
    mov edi, ebx
    sub edi, esi
    nop                     # preserve call offsets
    push edi
    push ecx
    push dword ptr [ebp-0x13c]
    push 1
    push dword ptr [ebp-0x12c]
    push ebx
    push ecx
    branch 0xe8, 0x6179c2-0x6c2b48, candle
    branch 0xe8, 0x6179c2-0x6c2b48, candle
    branch 0xe9, 0x617b31-0x6c2b48, candle

.section .chart617aaa,"ax"
grid:
    mov eax, [ebp-0xa4]
    mov edx, 13
    cmp eax, 333
    je small
    mov edx, 25
small:
    push edx
    push dword ptr [ebp-0xb4]
    sub eax, edx
    push eax
    push 1
    push 0
    push 0
    push 0
    mov eax, 5
    branch 0xe9, 0x617622-0x617aaa, grid

.section .chart6c2bc0,"ax"
pixel_size:
    # MapDialogRect rounds each edge independently. At this point ECX/EDX
    # are pixel sizes, but the original dialog width is still on the stack.
    cmp dword ptr [ebp+0x30], 0x3006
    jne wick
    mov edx, 1
    jmp store_size
wick:
    # Bodies share their wick's color ID but span three or five units.
    cmp dword ptr [ebp+0x20], 1
    jne store_size
    cmp dword ptr [ebp+0x30], 0x300a
    je thin
    cmp dword ptr [ebp+0x30], 0x300c
    je thin
    cmp dword ptr [ebp+0x30], 0x300e
    jne store_size
thin:
    push 1
    pop ecx
store_size:
    mov [ebp+0x20], ecx
    mov [ebp+0x1c], edx
    branch 0xe9, 0x6baead-0x6c2bc0, pixel_size

.section .chart6c2c00,"ax"
# Diagram static controls. Forward the ten arguments, including any click
# handler, then set the font on the HWND returned by the constructor.
diagram:
    .rept 10
    push dword ptr [esp+40]
    .endr
    branch 0xe8, 0x6bae11-0x6c2c00, diagram
    call bold
    ret 40
bold:
    push eax
    push eax
    push 0x30
    call here
here:
    pop ecx
    mov ecx, [ecx+0x6c4000-0x6c2c3e] # 6c4000: font array (see dashboard_inputs)
    push dword ptr [ecx]
    push 1
    branch 0xe8, 0x6bb36e-0x6c2c00, diagram
    pop eax
    ret

.org 0x60
# The game pads YEAR and dates to fixed columns. Keep the start of
# each word at its original column (14/3 dialog units per character).
years:
    pushad
    xor edi, edi
    mov esi, [ebp-0xd0]
    test esi, esi
    jz done
scan:
    cmp edi, [esi-4]
    jae done
    cmp byte ptr [esi+edi], 32
    ja word_start
    inc edi
    jmp scan
word_start:
    branch 0xe8, 0x6bf0fb-0x6c2c00, diagram
    call parent
parent:
    pop eax
    push dword ptr [eax+0x6c3568-0x6c2c85]
    push 0x208
    mov edx, esi
    branch 0xe8, 0x6bf0ac-0x6c2c00, diagram
    imul eax, edi, 14
    inc eax
    xor edx, edx
    mov ecx, 3
    div ecx
    add eax, [ebp-0xa4]
    push 0
    push eax
    lea ecx, [edi+1]
    xor eax, eax
letter:
    inc edi
    inc eax
    cmp edi, [esi-4]
    jae emit
    cmp byte ptr [esi+edi], 32
    ja letter
emit:
    branch 0xe8, 0x6ba1c9-0x6c2c00, diagram
    push dword ptr [ebp-0xa8]
    push 44
    push 12
    push 0
    push 0
    push 0
    mov eax, 5
    branch 0xe8, 0x6bae11-0x6c2c00, diagram
    call bold
    jmp scan
done:
    popad
    branch 0xe9, 0x61663c-0x6c2c00, diagram
