# clang -target i686-windows-gnu -c assets/gazette.s -o gazette.obj
# Prepend ".set EVENING,1" for evening.txt. The engine sets its color operands.
# Newspaper extension of the dashboard color handler at VA 0x7eb000.
.intel_syntax noprefix
.text
start:
    mov eax,[ebp+12]
    cmp eax,0x134                 # WM_CTLCOLORLISTBOX
    je identify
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
    cmp dword ptr [ebp+12],0x134
    je news
    jmp two_lines
other_static:
    cmp eax,121                   # Industry Group caption
    je industry
    cmp eax,120                   # next earnings
    je status
    cmp eax,141                   # date
    je status
.ifdef EVENING
    cmp eax,176                   # Stock price
    je ivory
    cmp eax,208                   # Cash
    je ivory
    cmp eax,211                   # Other Assets
    je ivory
    cmp eax,214                   # Total Assets
    je ivory
    cmp eax,217                   # Less Debt
    je debt
    cmp eax,218                   # Net Worth
    jne resume
ivory:
    call text_ink
    jmp field
debt:
    call loss_ink
    .org 168,0x90
.else
    cmp eax,176                   # stock price
    je field
    cmp eax,208
    je field
    cmp eax,211
    je field
    cmp eax,214
    je field
    cmp eax,217                   # Less Debt amount, regardless of sign
    jne net
    push 0x301ca2                 # same red as the label
    push esi
    call [edi+0x4a0]
    jmp field
net:
    cmp eax,218
    jne resume
.endif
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

# Reserve just the pixels used for rules in the current paint DC.
# Controls retain their original bounds, default text drawing and input.
news:
    cmp eax,205
    jne resume
.ifdef EVENING
    call text_ink
    .org 491,0x90
.else
    push 0                        # black ink on paper
    push esi
    call [edi+0x4a0]
.endif
    push 0
    push 0
    push 0x1a1                    # LB_GETITEMHEIGHT
    push dword ptr [ebp+20]
    call [edi+0x660]
    cmp eax,15                    # measured PT Serif row, two blank top pixels
    jne resume
    sub esp,20
    mov ebx,esp
    push 0xd1e2fa                 # #fae2d1, softer than the quote rules
    call [edi+0x420]              # CreateSolidBrush
    test eax,eax
    jz cleanup
    call setup
    jz release
    push 15
    pop dword ptr [ebx+4]
lines:
    mov eax,[ebx+4]
    cmp eax,90                    # six interior rules, no outer frame
    ja release
    cmp eax,[ebx+12]
    jae release
    push dword ptr [ebx+12]
    inc eax
    mov [ebx+12],eax
    call rule
    pop dword ptr [ebx+12]
    add dword ptr [ebx+4],15
    jmp lines
release:
    push dword ptr [ebx+16]
    call [edi+0x428]              # DeleteObject, only for the news brush
    jmp cleanup
industry:
    sub esp,20
    mov ebx,esp
    mov eax,[ebp-0x88]            # borrow the existing caption brush
    call setup
    jz cleanup
    push dword ptr [ebx+16]
    push ebx
    push esi
    call [edi+0x5ec]              # cover the inset before moving the text
    push 0
    push 0
    push 8
    push esi
    call [edi+0x13d8]
    jmp cleanup
status:
    # Top fields have no native frame. Leave the shared horizontal
    # divider to the lower fields' native one-pixel top edge.
    sub esp,20
    mov ebx,esp
    push 6                        # COLOR_WINDOWFRAME
    call [edi+0x614]
    call setup
    jz cleanup
    push dword ptr [ebx+12]
    push 1
    pop dword ptr [ebx+12]
    call rule
    pop dword ptr [ebx+12]
    push dword ptr [ebx+8]
    push 1
    pop dword ptr [ebx+8]
    call rule
    pop dword ptr [ebx+8]
    mov eax,[ebx+8]
    dec eax
    mov [ebx],eax
    call rule
cleanup:
    add esp,20
    jmp resume
setup:
    # Client RECT and caller-supplied brush. Return ZF on failure.
    mov [ebx+16],eax
    test eax,eax
    jz endsetup
    push ebx
    push dword ptr [ebp+20]
    call [edi+0x5f0]
    test eax,eax
endsetup:
    ret
rule:
    push dword ptr [ebx+16]
    push ebx
    push esi
    call [edi+0x5ec]
    test eax,eax
    jz skip
    push dword ptr [ebx+12]
    push dword ptr [ebx+8]
    push dword ptr [ebx+4]
    push dword ptr [ebx]
    push esi
    call [edi+0x13dc]             # ExcludeClipRect
skip:
    ret

# Only the initial dashboard font pass. Cache one shared process-lifetime
# font in unused .link padding, never allocate on repaint or combo changes.
.org 768
headings:
    pushfd
    pushad
    call fontbase
fontbase:
    pop edi
    .set api,0x760000-0x7eb000-(fontbase-start)
    .set descriptor,font-fontbase
    .set headings_list,ids-fontbase
    lea esi,[edi+headings_list]
    lea eax,[edi+descriptor]
    lea edi,[edi+api]
    mov ebx,[edi+0x1398]
    test ebx,ebx
    jnz next
    push eax
    call [edi+0x414]              # CreateFontIndirectA
    test eax,eax
    jz restored
    mov ebx,eax
    mov [edi+0x1398],eax
next:
    movzx eax,word ptr [esi]
    add esi,2
    test eax,eax
    jz restored
    push eax
    push dword ptr [edi-0x9cad0]  # dashboard HWND at 0x6c3530
    call [edi+0x600]              # GetDlgItem
    test eax,eax
    jz next
    push 0
    push ebx
    push 0x30                     # WM_SETFONT
    push eax
    call [edi+0x660]
    jmp next
restored:
    popad
    popfd
    .byte 0xe9
    .long 0x6c29b0-0x7eb000-(.-start)-4
ids:
    .short 100,101,103,111,113,121,122,124,950,0
font:
    .long -13,0,0,0,700
    .byte 0,0,0,1,0,0,4,0
    .asciz "PT Serif"
    .zero 23
.org 960
    .long 0x3eb3cc,0x3eb3e2,0
    .short 0
    .asciz "OffsetViewportOrgEx"
    .short 0
    .asciz "ExcludeClipRect"

# Commodity Trading Desk WM_CTLCOLOR return path only. Leave native
# drawing alone for enabled buttons and all other controls.
.org 1024
commodity:
    cmp dword ptr [ebp+12],0x135
    jne desk_done
    call desk_base
desk_base:
    pop edi
    .set desk_api,0x760000-0x7eb000-(desk_base-start)
    lea edi,[edi+desk_api]
    push dword ptr [ebp+20]
    call [edi+0x5fc]
    sub eax,542
    cmp eax,14
    ja desk_done
    test al,1
    jnz desk_done
    push -16                      # GWL_STYLE, read only
    push dword ptr [ebp+20]
    call [edi+0x618]
    test eax,0x08000000           # WS_DISABLED
    jz desk_done
    mov esi,[ebp+16]
    sub esp,92                    # RECT, SIZE, length and caption
    mov ebx,esp
    push ebx
    push dword ptr [ebp+20]
    call [edi+0x5f0]
    test eax,eax
    jz desk_free
    push 64
    lea eax,[ebx+28]
    push eax
    push dword ptr [ebp+20]
    call [edi+0x620]              # read the current caption
    test eax,eax
    jz desk_free
    cmp eax,63
    jae desk_free
    # Strip mnemonic markers only in the temporary display copy.
    xor ecx,ecx
    xor edx,edx
copy_label:
    mov al,[ebx+28+ecx]
    inc ecx
    test al,al
    jz measure
    cmp al,38
    je copy_label
    mov [ebx+28+edx],al
    inc edx
    jmp copy_label
measure:
    mov [ebx+24],edx
    lea eax,[ebx+16]
    push eax
    push edx
    lea eax,[ebx+28]
    push eax
    push esi
    call [edi+0x454]
    test eax,eax
    jz desk_free
    push 16                       # subdued outline
    call desk_fill
    inc dword ptr [ebx]
    inc dword ptr [ebx+4]
    dec dword ptr [ebx+8]
    dec dword ptr [ebx+12]
    push 15                       # paper
    call desk_fill
    mov [ebp-0x88],eax
    push 15
    call [edi+0x610]
    push eax
    push esi
    call [edi+0x47c]
    push 17                       # COLOR_GRAYTEXT
    call [edi+0x610]
    push eax
    push esi
    call [edi+0x4a0]
    push dword ptr [ebx+24]
    lea eax,[ebx+28]
    push eax
    mov eax,[ebx+12]
    inc eax
    sub eax,[ebx+20]
    sar eax,1
    push eax
    mov eax,[ebx+8]
    inc eax
    sub eax,[ebx+16]
    sar eax,1
    push eax
    push esi
    call [edi+0x4b0]
    test eax,eax
    jz desk_free
    # Keep Wine's embossed text out of this paint DC.
    inc dword ptr [ebx+12]
    inc dword ptr [ebx+8]
    push dword ptr [ebx+12]
    push dword ptr [ebx+8]
    push 0
    push 0
    push esi
    call [edi+0x13dc]
desk_free:
    add esp,92
desk_done:
    .byte 0xe9
    .long 0x6286cc-0x7eb000-(.-start)-4
desk_fill:
    push dword ptr [esp+4]
    call [edi+0x614]
    push eax
    push eax
    push ebx
    push esi
    call [edi+0x5ec]
    pop eax
    ret 4

# Center the three 30px, two-line captions in their 34px clients.
two_lines:
    cmp eax,244
    je inset
    cmp eax,246
    je inset
    cmp eax,249
    jne other_static
inset:
    mov eax,[ebp-0x88]
    test eax,eax
    jz resume
    sub esp,20
    mov ebx,esp
    call setup
    jz cleanup
    push dword ptr [ebx+16]
    push ebx
    push esi
    call [edi+0x5ec]
    mov eax,[ebx+12]
    sub eax,30
    jle cleanup
    shr eax,1
    push 0
    push eax
    push 0
    push esi
    call [edi+0x13d8]
    jmp cleanup

# Shared report list 301, after its normal brush has been selected.
# Read only visible list rows. No changes to the strings or selection.
.org 1536
report:
    cmp dword ptr [ebp+12],0x134   # WM_CTLCOLORLISTBOX
    jne report_done
    call report_base
report_base:
    pop edi
    .set report_api,0x760000-0x7eb000-(report_base-start)
    lea edi,[edi+report_api]
    mov esi,[ebp+16]
    sub esp,304                    # RECT, client, index, SIZE, 256 byte text
    mov ebx,esp
    lea eax,[ebx+16]
    push eax
    push dword ptr [ebp+20]
    call [edi+0x5f0]
    test eax,eax
    jz report_free
    # Cover the exposed paper margin before offsetting the viewport.
    mov dword ptr [ebx+24],5
    push dword ptr [ebp-0x88]
    lea eax,[ebx+16]
    push eax
    push esi
    call [edi+0x5ec]
    push 0
    push 0
    push 0x188                     # LB_GETCURSEL, snapshot once per paint
    call list_msg
    mov [ebx+24],eax               # reuse the margin RECT's right edge
    push 0
    push 0
    push 0x18e                     # LB_GETTOPINDEX
    call list_msg
    test eax,eax
    js report_pad
    mov [ebx+32],eax
    mov dword ptr [ebx+44],64      # cap work on unexpected metrics
report_row:
    push ebx
    push dword ptr [ebx+32]
    push 0x198                     # LB_GETITEMRECT
    call list_msg
    test eax,eax
    jle report_pad
    mov eax,[ebx+4]
    cmp eax,[ebx+28]
    jge report_pad
    # Native selection starts at the shifted origin. Extend it into
    # the inset before drawing text, including on long or clipped rows.
    mov eax,[ebx+24]
    cmp eax,[ebx+32]
    jne read_row
    push 13                        # COLOR_HIGHLIGHT
    call [edi+0x614]
    push dword ptr [ebx+8]
    mov dword ptr [ebx+8],5
    push eax
    push ebx
    push esi
    call [edi+0x5ec]
    pop dword ptr [ebx+8]
read_row:
    push 0
    push dword ptr [ebx+32]
    push 0x18a                     # LB_GETTEXTLEN, including possible overestimate
    call list_msg
    cmp eax,255
    ja report_next
    lea eax,[ebx+48]
    push eax
    push dword ptr [ebx+32]
    push 0x189                     # LB_GETTEXT into scratch only
    call list_msg
    cmp eax,255
    ja report_next
trim:
    test eax,eax
    jz blank
    cmp byte ptr [ebx+47+eax],32
    jne suffix
    dec eax
    jmp trim
blank:
    # Mask only the empty leading spacer. Its background still follows
    # native selection when the user arrows back to the first row.
    cmp dword ptr [ebx+32],0
    jne report_next
    jmp row_background
suffix:
    # Only a padded trailing @C plus four digits after column 100.
    # Never clip arbitrary data at a fixed screen coordinate.
    cmp eax,106
    jb report_next
    sub eax,6
    cmp dword ptr [ebx+44+eax],0x20202020
    jne report_next
    cmp word ptr [ebx+48+eax],0x4340
    jne report_next
    mov ecx,4
digits:
    # Check the final four bytes in reverse.
    lea edx,[ebx+49+eax]
    mov dl,[edx+ecx]
    sub dl,48
    cmp dl,9
    ja report_next
    loop digits
    lea ecx,[ebx+36]
    push ecx
    push eax
    lea eax,[ebx+48]
    push eax
    push esi
    call [edi+0x454]               # Measure in the actual list font
    test eax,eax
    jz report_next
    mov eax,[ebx+36]
    add eax,5
    add [ebx],eax
    cmp eax,[ebx+8]
    jge report_next
row_background:
    mov eax,[ebx+24]
    cmp eax,[ebx+32]
    jne mask
    push 13                        # preserve selected-row highlight
    call [edi+0x614]
    jmp cover
mask:
    mov eax,[ebp-0x88]
cover:
    push eax
    push ebx
    push esi
    call [edi+0x5ec]
    test eax,eax
    jz report_next
    push dword ptr [ebx+12]
    push dword ptr [ebx+8]
    push dword ptr [ebx+4]
    push dword ptr [ebx]
    push esi
    call [edi+0x13dc]              # ExcludeClipRect on this DC only
report_next:
    inc dword ptr [ebx+32]
    dec dword ptr [ebx+44]
    jnz report_row
report_pad:
    push 0
    push 0
    push 5
    push esi
    call [edi+0x13d8]
report_free:
    add esp,304
report_done:
    .byte 0xe9
    .long 0x418391-0x7eb000-(.-start)-4
list_msg:
    pop edx
    push dword ptr [ebp+20]
    push edx
    jmp [edi+0x660]                # SendMessageA

.ifdef EVENING
.org 2006
text_ink:
    push 0x112233
    jmp set_ink
loss_ink:
    push 0x301ca2
set_ink:
    push esi
    call [edi+0x4a0]
    ret
.endif
