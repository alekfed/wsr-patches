# clang -target i386-linux-gnu -c assets/dashboard.s -o dashboard.o
# .text starts at VA 0x6c2d40. Only the dashboard color handler calls it.
.intel_syntax noprefix
.text
start:
    cmp dword ptr [ebp+12], 0x138  # WM_CTLCOLORSTATIC
    jne done
    call base
base:
    pop esi
    .set here,0x6c2d40+(base-start)
    .set getid,0x7605fc-here
    .set client,0x7605f0-here
    .set sysbrush,0x760614-here
    .set fill,0x7605ec-here
    .set viewport,0x7613d8-here
    .set controls,ids-base
    push dword ptr [ebp+20]
    call [esi+getid]
    cmp eax,255
    ja done
    lea edi,[esi+controls]
    mov ecx,24
    repne scasb
    jne done

    # Paint the exposed strip with the same brush as the control.
    mov ebx,[ebp-0x88]
    # Balance sheet statics use the system face via default painting.
    # Their five matches leave 14 through 10 IDs in ECX.
    cmp ecx,14
    ja ready
    cmp ecx,10
    jb ready
    push ecx
    push 15  # COLOR_BTNFACE follows the active theme
    call [esi+sysbrush]
    pop ecx
    mov ebx,eax
ready:
    test ebx,ebx
    jz shift
    push ecx
    sub esp,16
    push esp
    push dword ptr [ebp+20]
    call [esi+client]
    mov eax,esp
    push ebx
    push eax
    push dword ptr [ebp+16]
    call [esi+fill]
    add esp,16
    pop ecx
shift:
    # First nine IDs have two lines in a 38px client. All remaining
    # controls are right-aligned amounts. Leave hit testing unchanged.
    push 0
    cmp ecx,15
    jb number
    push 3
    push 0
    jmp paint
number:
    push 0
    push -3
paint:
    push dword ptr [ebp+16]
    call [esi+viewport]
done:
    # Resume the original epilogue, which restores ESI, EDI and EBX.
    .byte 0xe9
    .long 0x40969d-0x6c2d40-(.-start)-4
ids:
    .byte 125,126,127,128,129,130,131,132,134
    .byte 208,211,214,217,218
    .byte 114,157,154,159,153,152,158,161,163,165
