# clang -target i686-windows-gnu -c assets/newspaper.s -o newspaper.obj
# engine.py supplies the displacement to the existing Win32 imports.
.intel_syntax noprefix
.text
strip:
    pushad
    call base
base:
    pop edi
    add edi,0x11223344
    sub esp,16
    mov esi,esp
    push esi
    push dword ptr [ebp+20]
    call [edi+0x5f0]               # GetClientRect
    test eax,eax
    jz done
    mov ebx,[esi+12]
    push 19                       # cover the full 13px caption background
    pop dword ptr [esi+12]         # FillRect is clipped to the client DC
paint:
    mov al,16                      # COLOR_BTNSHADOW matches the caption
    call fill
    push 1
    pop dword ptr [esi+12]
    mov al,21                        # COLOR_3DDKSHADOW
    call fill
    cmp byte ptr [esi+52],0       # only the quote group gets row rules
    je caption
    sub ebx,418
    cmp ebx,2                      # quote panel, 258 units at 13/8
    ja caption
    mov ebx,600                    # first rule at 75 px, in eighths
    push 8
    pop dword ptr [esi]
    sub dword ptr [esi+8],8
rows:
    mov eax,ebx
    shr eax,3
    mov [esi+4],eax
    inc eax
    mov [esi+12],eax
    mov al,16
    call fill
    add bx,195                    # 15 vertical dialog units
    cmp bx,3135
    jb rows
caption:
    # Wine paints a background under the caption. Keep it below the rule.
    push 0
    push 1
    push 0
    push dword ptr [ebp+16]
    call [edi+0x13d8]              # OffsetViewportOrgEx
done:
    add esp,16
    popad
    ret 4
fill:
    movzx eax,al
    push eax
    call [edi+0x614]               # GetSysColorBrush, borrowed
    test eax,eax
    jz skip
    push eax
    push esi
    push dword ptr [ebp+16]
    call [edi+0x5ec]
skip:
    ret

# Preserve the existing label loop. EBP is its position-independent base.
.org 168
label:
    push 0
    push ebx
    push eax
    mov al,[esi-1]
    lea edi,[ebp-25]               # ID table at 0x2c1d9e
    push 17
    pop ecx
    cld
    repne scasb
    pop eax
    jne send
    mov edx,[ebp+0x1649]
    pop edi
    push dword ptr [edx]          # slot 0 includes its stock fallback
send:
    push 0x30
    .byte 0xe9
    .long 0x2c1ded-0x2c20da-(.-label)-4
.org 206
ids:
    .byte 169,176,208,211,214,217,218,114,157,154,159,153,152,158,161,163,165
