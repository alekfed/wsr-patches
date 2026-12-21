# clang -target i686-windows-gnu -c assets/gazette.s -o gazette.obj
# Light-only extension of the dashboard color handler at VA 0x7eb000.
.intel_syntax noprefix
.text
start:
    mov eax,[ebp+12]
    cmp eax,0x135                 # WM_CTLCOLORBTN
    je identify
    cmp eax,0x138                 # WM_CTLCOLORSTATIC
    jne resume
identify:
    call base
base:
    pop edi
    .set imports,0x760000-0x7eb000-(base-start)
    lea edi,[edi+imports]
    push dword ptr [ebp+20]
    call [edi+0x5fc]              # GetDlgCtrlID
    mov esi,[ebp+16]              # control DC
    cmp dword ptr [ebp+12],0x135
    je button
    cmp eax,176                   # stock price
    je field
    cmp eax,208
    je field
    cmp eax,211
    je field
    cmp eax,214
    je field
    cmp eax,217
    je field
    cmp eax,218
    jne resume
field:
    push 16                       # COLOR_BTNSHADOW, salmon
    call [edi+0x614]
    test eax,eax
    jz resume
    mov [ebp-0x88],eax
    push 16
    call [edi+0x610]              # GetSysColor
    push eax
    push esi
    call [edi+0x47c]              # SetBkColor
resume:
    .byte 0xe9
    .long 0x6c2d40-0x7eb000-(.-start)-4
button:
    cmp eax,1                     # native default Go only
    jne resume
    sub esp,44                    # RECT, SIZE, caption length, 16-byte caption
    mov ebx,esp
    push ebx
    push dword ptr [ebp+20]
    call [edi+0x5f0]              # GetClientRect
    test eax,eax
    jz finish
    push 16
    lea eax,[ebx+28]
    push eax
    push dword ptr [ebp+20]
    call [edi+0x620]              # GetWindowTextA
    test eax,eax
    jz finish
    mov [ebx+24],eax
    lea ecx,[ebx+16]
    push ecx
    push eax
    lea eax,[ebx+28]
    push eax
    push esi
    call [edi+0x454]              # GetTextExtentPoint32A
    test eax,eax
    jz finish
    push 0
    push 0
    push 0xf2                     # BM_GETSTATE (read only)
    push dword ptr [ebp+20]
    call [edi+0x660]
    push eax
    test al,8                     # BST_FOCUS: thin ink outline
    jz interior
    push 6                        # COLOR_WINDOWFRAME
    call [edi+0x614]
    push eax
    push ebx
    push esi
    call [edi+0x5ec]
    inc dword ptr [ebx]
    inc dword ptr [ebx+4]
    dec dword ptr [ebx+8]
    dec dword ptr [ebx+12]
interior:
    push 13                       # COLOR_HIGHLIGHT, borrowed teal brush
    call [edi+0x614]
    test eax,eax
    jz fallback
    mov [ebp-0x88],eax
    push eax
    push ebx
    push esi
    call [edi+0x5ec]
    push 13
    call [edi+0x610]
    push eax
    push esi
    call [edi+0x47c]
    push 0xffffff
    push esi
    call [edi+0x4a0]              # SetTextColor
    pop ecx
    and ecx,4                     # BST_PUSHED: shift caption one pixel
    shr ecx,2
    push dword ptr [ebx+24]
    lea eax,[ebx+28]
    push eax
    mov eax,[ebx+12]
    add eax,[ebx+4]
    sub eax,[ebx+20]
    sar eax,1
    add eax,ecx
    push eax
    mov eax,[ebx+8]
    add eax,[ebx]
    sub eax,[ebx+16]
    sar eax,1
    add eax,ecx
    push eax
    push esi
    call [edi+0x4b0]              # TextOutA
    test eax,eax
    jz finish
    # Wine paints a system face over custom button colors. Move only
    # the remaining native drawing outside this button's client clip.
    push 0
    push 0
    push dword ptr [ebx+8]
    inc dword ptr [esp]
    push esi
    call [edi+0x13d8]             # OffsetViewportOrgEx
    jmp finish
fallback:
    pop eax
finish:
    add esp,44
    jmp resume
