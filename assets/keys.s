.intel_syntax noprefix
.text
# Two entry points replay the original instructions after processing MSG.
first:
 call keys
 mov ecx,[ebx+32]
 jecxz skip
 ret
skip:
 add dword ptr [esp],24
 ret
.org 16
second:
 call keys
 push 32
 pop ecx
 ret
keys:
 pushad
 mov ecx,[esi+4]
 dec ch # subtract 0x100 (WM_KEYDOWN) from the high byte of CX
 jecxz keydown
exit_early:
 popad
 ret
keydown:
 mov eax,[esi+8]
 call lookup
letters:
 .ascii "1234567890KBFMOIH DN\t"  # VK_TAB
 .short 2,234,951,249,247,246,110,109,108,107,106,165,153,163,159,161,154,158,157,152,114 # reverse order for remaining ECX
lookup:
 pop edi
.set delta, 0x760600-0x6c2135-(letters-first)
 lea ebp,[edi+delta]         # USER32 import table
 mov ecx,[ebp+0x6c354c-0x760600] # Database Search dialog
 jecxz no_search
 jmp search
no_search:
 push 21
 pop ecx
 cld
 repne scasb
 jne exit_early
 add edi,ecx # first control ID
 movzx ebx,word ptr [edi+ecx*2]
 # Trust the receiving window, not the current message loop's dialog.
 mov edi,[ebp-643280]
 mov ecx,[esi]
 jecxz exit_early
 cmp ecx,edi
 je dashboard
 push ecx
 call dword ptr [ebp-4] # GetDlgCtrlID
 push eax
 push edi
 call dword ptr [ebp+0] # GetDlgItem
 cmp eax,[esi]                # must be the exact child of the dashboard
 jne exit_early
 jmp check_industry
normal_focus:
 push 0
 push 0
 push 0x87                   # WM_GETDLGCODE
 push dword ptr [esi]
 call dword ptr [ebp+96] # SendMessageA
 test al,0x84                # wants chars or all keys
 jnz exit_early
 cmp ebx,2
 ja dashboard
 test al,3                    # preserve controls requesting arrows or Tab
 jnz exit_early
dashboard:
 cmp ebx,2
 ja button
 push 17                       # preserve Ctrl+Tab
 call dword ptr [ebp+0x13b8-0x600] # GetKeyState
 test ax,ax
 js done
 push 16                       # VK_SHIFT
 call dword ptr [ebp+0x13b8-0x600]
 test ax,ax
 jns forward
 dec ebx
forward:
 call quote
 test ebx,ebx
 jz done
button:
 push ebx
 push edi
 call dword ptr [ebp+0] # GetDlgItem
 test eax,eax
 jz done
 push eax
 push -16
 push eax
 call dword ptr [ebp+24] # GetWindowLongA(GWL_STYLE)
 pop edx
 shr eax,24
 and al,0x18
 cmp al,0x10          # visible and enabled
 jne done
 xor eax,eax
 mov [esi+4],eax             # consume key including auto-repeat
 test byte ptr [esi+15],0x40
 jnz done
 cmp ebx,234
 je open_industry
 push edx
 push edx
 push ebx
 push 0x111                  # WM_COMMAND / BN_CLICKED
 push edi
 call dword ptr [ebp+96]
 pop ebx
 cmp dword ptr [esi+8],9
 je done
 mov al,[esi+8]
 sub al,48
 cmp al,9 # static chart fields cannot take focus
 jbe done
 call dword ptr [ebp+4] # restore focus only if dashboard is active
 cmp eax,edi
 jne done
 push ebx
 call dword ptr [ebp+100] # SetFocus
done:
 popad
 ret

# Return the same 801..815 control ID that WSR uses for a quote click.
quote:
 push esi
 mov dword ptr [esi+4],0
 mov edx,1
 cmp ebx,2
 je direction
 neg edx
direction:
 xor ebx,ebx
 lea esi,[ebp+0x6c6a98-0x760600] # WSR array descriptor (player, slot)
 mov eax,[ebp+0x6c3bd4-0x760600]
 sub eax,[esi+36]
 cmp eax,5
 ja finish
 cmp dword ptr [esi+32],16
 jne finish
 cmp dword ptr [esi+20],4
 jne finish
 cmp dword ptr [esi],0
 je finish
 shl eax,6
 add eax,[esi]
 mov esi,eax
 mov eax,[ebp+0x6c3a44-0x760600] # active company
 xor ecx,ecx
 cmp eax,11
 jl matched
 mov ecx,15
find_active:
 cmp [esi+ecx*4],eax
 je matched
 loop find_active
matched:
 # If absent, start just before the first or just after the last row.
 test ecx,ecx
 jnz scan
 test edx,edx
 jg scan
 mov ecx,16
scan:
 mov ebx,15
advance:
 add ecx,edx
 cmp ecx,16
 jne check_top
 mov ecx,1
check_top:
 test ecx,ecx
 jnz check_row
 mov ecx,15
check_row:
 cmp dword ptr [esi+ecx*4],11
 jl skip_row
 cmp [esi+ecx*4],eax
 jne select_row
skip_row:
 dec ebx
 jnz advance
 jmp finish
select_row:
 lea ebx,[ecx+800]
finish:
 pop esi
 ret

# Leave the dashboard's relocated captions in place.
.org 531
search:
 mov ebx,ecx
 mov edx,[esi]
 cmp edx,ebx
 je search_key
 test edx,edx
 jz other_window
 push edx
 call dword ptr [ebp-4]
 push eax
 push ebx
 call dword ptr [ebp]
 cmp eax,[esi]
 je search_key
other_window:
 mov eax,[esi+8]
 jmp no_search
search_key:
 mov edi,ebx
 push 17                         # allow Ctrl shortcuts
 call dword ptr [ebp+0xdb8]
 test ax,ax
 js search_end
 call search_lookup
search_letters:
 .ascii "EPWYMQLGRAXBVUIFTSK"
search_ids:
 .short 0x11c,0x11e,0x122,0x126,0x172,0x12a,0x16c,0x175,0x179,0x187
 .short 0x17f,0x181,0x17b,0x17d,0x180,0x166,0x168,0x169,0x16a
search_lookup:
 pop edx
 mov eax,[esi+8]
 mov ecx,19
match_key:
 cmp al,[edx+ecx-1]
 je search_found
 loop match_key
search_end:
 popad
 ret
search_found:
 movzx eax,word ptr [edx+ecx*2+17]
 push eax
 push edi
 call dword ptr [ebp]
 test eax,eax
 jz search_end
 mov ebx,eax
 push -16
 push ebx
 call dword ptr [ebp+24]
 and eax,0x18000000
 cmp eax,0x10000000
 jne search_end
 mov dword ptr [esi+4],0
 test byte ptr [esi+15],0x40
 jnz search_end
 call focus_box
 push 0
 push 0
 push 0xf5                       # BM_CLICK uses WSR's normal checkbox handler
 push ebx
 call dword ptr [ebp+96]
 cmp edi,[ebp+0x6c354c-0x760600]
 jne search_end
 call dword ptr [ebp+4]
 cmp eax,edi
 jne search_end
 call focus_box
 jmp search_end
focus_box:
 push 1
 push ebx
 push 0x28                       # WM_NEXTDLGCTL targets the checkbox by handle
 push edi
 call dword ptr [ebp+96]
 ret

industry_focus:
 push 0
 push 0
 push 0x157                     # CB_GETDROPPEDSTATE
 push eax
 call dword ptr [ebp+96]
 test eax,eax
 jnz done
 cmp ebx,234
 jne normal_focus
 jmp button
open_industry:
 mov ebx,edx
 push ebx
 call dword ptr [ebp+100]       # SetFocus
 push 0
 push 1
 push 0x14f                     # CB_SHOWDROPDOWN
 push ebx
 call dword ptr [ebp+96]
 jmp done
check_industry:
 push 234
 push edi
 call dword ptr [ebp]
 cmp eax,[esi]
 je industry_focus
 jmp normal_focus
