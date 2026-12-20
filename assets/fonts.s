.intel_syntax noprefix
.text
# The next free bytes after Type's font initializer are at VA 0x6c2960.
start:
    mov [ebx],eax                  # original store of stock font 5
    pushad
    call base
base:
    pop edi
    .set here,0x6c2960+(base-start)
    .set create,0x760414-here
    .set stock,0x760450-here
    .set records,descriptors-base
    lea esi,[edi+records]
    mov ebp,3
nextfont:
    add ebx,4
    push esi
    call [edi+create]
    test eax,eax
    jnz store
    movzx eax,byte ptr [esi+60]
    push eax
    call [edi+stock]
store:
    mov [ebx],eax
    add esi,64
    dec ebp
    jnz nextfont
    popad
    lea esp,[ebp-12]
    # Return to the original epilogue after the store.
    .byte 0xe9
    .long 0x4097b7-0x6c2960-(.-start)-4
.org 80
# Atlas initially uses regular text. engine.py redirects this lookup to slot 0.
labels:
    pushfd
    pushad
    call labelbase
labelbase:
    pop ebp
    .set addr,0x6c2960+(labelbase-start)
    .set handles,0x6c4000-addr
    .set desk,0x6c3530-addr
    .set item,0x760600-addr
    .set send,0x760660-addr
    .set ids,controls-labelbase
    mov ebx,[ebp+handles]
    test ebx,ebx
    jz done
    mov ebx,[ebx+24]
    test ebx,ebx
    jz done
    lea esi,[ebp+ids]
next:
    movzx eax,byte ptr [esi]
    inc esi
    test eax,eax
    jz done
    push eax
    push dword ptr [ebp+desk]
    call [ebp+item]
    test eax,eax
    jz next
    push 0
    push ebx
    push 0x30                     # WM_SETFONT
    push eax
    call [ebp+send]
    jmp next
done:
    popad
    popfd
    # Tail call the original routine from the dashboard setup.
    .byte 0xe9
    .long 0x424754-0x6c2960-(.-start)-4
controls:
    .byte 139,138,137,136,135,208,211,214,217,218
    .byte 142,151,148,145,169,176,181,190
    .byte 117,114,116,152,115,153,118,154,160,159
    .byte 162,161,164,163,166,165,155,157,156,158,0
.org 224
descriptors:
