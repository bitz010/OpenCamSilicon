// Original-OS4-derived allocator request hooks. Direct B trampolines only.
// One full valid control-word snapshot per invocation in original stack padding
// [sp+0x98,sp+0x9b]. Control remains aligned at BSS VA0xc080, OFF by default.
// Tagged word: A5 | (dcgQ8-256)<<12 | (loficQ8-256), each Q8 in256..4096.
// Legacy word1 requests16/1. These are allocator requests, not physical readback.
.text
.p2align 2
.global x17_sw_entry,x17_sw_ratio,x17_sw_floor_float,x17_sw_floor_code
.extern x17_sw_control
.extern x17_sw_resume_entry,x17_sw_resume_ratio,x17_sw_resume_float,x17_sw_resume_code

// Exact IEEE binary32 representation of unsigned Q8 in256..4096. Integer-only
// normalization: exponent=150-clz(q8); mantissa=(q8<<clz(q8))>>8 without bit23.
// No FP scratch or FPSR side effects. Both arguments are disposable W registers.
.macro x17_q8_bits value, scratch
    clz \scratch,\value
    lsl \value,\value,\scratch
    lsr \value,\value,#8
    and \value,\value,#0x7fffff
    neg \scratch,\scratch
    add \scratch,\scratch,#150
    orr \value,\value,\scratch,lsl #23
.endm

x17_sw_entry:
    str d12,[sp,#0x90]             // displaced original0x4038
    stp x16,x17,[sp,#-16]!
    str x3,[sp,#-16]!
    mrs x17,nzcv
    str wzr,[sp,#0xb8]             // originalSP+0x98; default OFF/invalid
    cbz x0,1f
    cbz x1,1f
    ldr w16,[x1,#0x18]
    cmp w16,#5
    b.ne 1f
    adrp x16,x17_sw_control
    add x16,x16,:lo12:x17_sw_control
    ldar w16,[x16]                 // only live-control load in this invocation
    cmp w16,#1
    b.eq 2f
    lsr w3,w16,#24
    cmp w3,#0xa5
    b.ne 1f
    ubfx w3,w16,#12,#12
    cmp w3,#0xf00                  // offset <=3840 => Q8 <=4096
    b.hi 1f
    and w3,w16,#0xfff
    cmp w3,#0xf00
    b.hi 1f
2:  str w16,[sp,#0xb8]             // retain BOTH requests in one validated word
1:  msr nzcv,x17
    ldr x3,[sp],#16
    ldp x16,x17,[sp],#16
    b x17_sw_resume_entry

x17_sw_ratio:
    fdiv s10,s29,s28               // displaced original0x4974, including FPSR
    stp x16,x17,[sp,#-16]!
    str x3,[sp,#-16]!
    mrs x17,nzcv
    ldr w16,[sp,#0xb8]
    cbz w16,5f
    cmp w16,#1
    b.eq 3f
    ubfx w16,w16,#12,#12
    add w16,w16,#256
    b 4f
3:  mov w16,#4096                 // legacy DCG target16
4:  x17_q8_bits w16,w3
    fmov s10,w16                  // only the displaced scalar output changes
5:  msr nzcv,x17
    ldr x3,[sp],#16
    ldp x16,x17,[sp],#16
    b x17_sw_resume_ratio

x17_sw_floor_float:
    mov w3,#0x3fe30000             // displaced original0x4e08:1.7734375
    stp x16,x17,[sp,#-16]!
    mrs x17,nzcv
    ldr w16,[sp,#0xa8]
    cbz w16,8f
    cmp w16,#1
    b.eq 6f
    and w3,w16,#0xfff
    add w3,w3,#256
    b 7f
6:  mov w3,#256                   // legacy LOFIC minimum1
7:  x17_q8_bits w3,w16
8:  msr nzcv,x17
    ldp x16,x17,[sp],#16
    b x17_sw_resume_float

x17_sw_floor_code:
    stp x16,x17,[sp,#-16]!
    ldr w16,[sp,#0xa8]
    cbz w16,11f
    cmp w16,#1
    b.eq 9f
    and w8,w16,#0xfff
    add w8,w8,#256
    b 10f
9:  mov w8,#256                   // same Q8 unit as original allocator clamp
10: cmp w1,w8                     // final NZCV and selected floor agree
    b 12f
11: cmp w1,#454                   // displaced original0x4e50
12: ldp x16,x17,[sp],#16
    b x17_sw_resume_code
