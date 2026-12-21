# clang -target i686-windows-gnu -c assets/newspaper.s -o newspaper.obj
# Two display-only helpers. engine.py supplies the IAT displacement.
.intel_syntax noprefix
.text
strip:
    pushad
    call base
base:
    pop edi
    add edi, 0x11223344             # GDI32 and USER32 IAT base
    sub esp,16
    push esp
    push dword ptr [ebp+20]         # child HWND
    call [edi+0x5f0]                # GetClientRect
    test eax,eax
    jz done
    cmp dword ptr [esp+12],17
    jbe brush
    mov dword ptr [esp+12],17
brush:
    push 15                         # COLOR_BTNFACE matches palette slot 32
    call [edi+0x614]                # GetSysColorBrush (borrowed)
    test eax,eax
    jz done
    mov edx,esp
    push eax
    push edx
    push dword ptr [ebp+16]         # paint DC
    call [edi+0x5ec]                # FillRect
done:
    add esp,16
    popad
    ret

.org 80
# Inside the existing dashboard WM_SETFONT loop ESI points past the ID,
# EBX holds the regular font and EBP is the original position-independent base.
label:
    push 0
    mov edx,ebx
    movzx ecx,byte ptr [esi-1]
    push eax
    push edi
    mov eax,ecx
    call here
here:
    pop edi
    .set offset_ids, ids-here
    lea edi,[edi+offset_ids]
    mov ecx,17
    cld
    repne scasb
    jne send
    mov ecx,[ebp+0x1649]            # same font array as assets/fonts.s
    cmp dword ptr [ecx],0
    je send
    mov edx,[ecx]                   # bold slot zero
send:
    pop edi
    pop eax
    push edx
    push 0x30
    push eax
    call [ebp+0x9dca9]              # SendMessageA
    ret
ids:
    .byte 169,176,208,211,214,217,218,114,157,154,159,153,152,158,161,163,165
