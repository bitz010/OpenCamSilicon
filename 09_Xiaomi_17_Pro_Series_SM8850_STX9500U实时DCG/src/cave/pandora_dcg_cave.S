/*
 * pandora_dcg_cave.S — Position-independent ARM64 runtime DCG ratio & LOFIC floor hook
 * Target: Xiaomi 17 Pro (pandora, OS4.0.10.0.XBLCNXM)
 *         com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so
 *         com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so
 * Injected at file/vaddr 0x7C10 (inside existing R-X PT_LOAD[2] 16KB page, p_filesz/memsz -> 0x4000).
 *
 * Control file (16 bytes LE, SELinux vendor_camera_data_file):
 *   /data/vendor/camera/pandora_dcg_ctrl.bin
 *   [+0x00] uint32_t magic     = 0x31474344 ('DCG1')
 *   [+0x04] uint32_t mode      = 0 (Auto/Stock passthrough) | 1 (Fixed DCG ratio)
 *   [+0x08] float    dcg_ratio = clamped to [1.0f, 16.0f]
 *   [+0x0C] float    lofic_min = 0.0f (Stock 1.4f / 0xB3) | [1.0f, 15.9375f]
 */

    .text
    .align 4

/* Entry 1: Pure DCG path (hooked from 0x4374 and 0x44c8; displaced `ldr s6, [x21]`) */
    .global cave_dcg_s8
    .type cave_dcg_s8, %function
cave_dcg_s8:
    bti c
    ldr s6, [x21]
    sub sp, sp, #224
    stp x0, x1, [sp, #0]
    mov w0, #0
    b cave_common
    .size cave_dcg_s8, .-cave_dcg_s8

/* Entry 2: 14+12 LOFIC DCG ratio path (hooked from 0x46dc; displaced `movz w10, #0x437f, lsl #16`) */
    .global cave_dcg_s9
    .type cave_dcg_s9, %function
cave_dcg_s9:
    bti c
    movz w10, #0x437f, lsl #16
    sub sp, sp, #224
    stp x0, x1, [sp, #0]
    mov w0, #1
    b cave_common
    .size cave_dcg_s9, .-cave_dcg_s9

/* Entry 3: 14+12 LOFIC min analog gain floor (hooked from 0x4888; displaced `fmov s24, w10`) */
    .global cave_lofic_min
    .type cave_lofic_min, %function
cave_lofic_min:
    bti c
    fmov s24, w10
    sub sp, sp, #224
    stp x0, x1, [sp, #0]
    mov w0, #2
    b cave_common
    .size cave_lofic_min, .-cave_lofic_min

/* Shared fail-closed syscall reader & register-transparent updater */
cave_common:
    stp x2,  x3,  [sp, #16]
    stp x4,  x5,  [sp, #32]
    stp x6,  x7,  [sp, #48]
    stp x8,  x9,  [sp, #64]
    stp x10, x11, [sp, #80]
    stp x12, x13, [sp, #96]
    stp x14, x15, [sp, #112]
    stp x16, x17, [sp, #128]
    stp x29, x30, [sp, #144]
    mrs x9, nzcv
    str x9,       [sp, #160]
    stp q0,  q1,  [sp, #176]

    /* Stash action tag (0=s8, 1=s9, 2=lofic_min) in w16 */
    mov w16, w0

    /* openat(AT_FDCWD=-100, ctrl_path, O_RDONLY=0, 0) */
    mov x0, #-100
    adr x1, ctrl_path
    mov x2, #0
    mov x3, #0
    mov x8, #56
    svc #0
    tbnz x0, #63, .Ldone
    mov x17, x0

    /* read(fd, sp+208, 16) */
    add x1, sp, #208
    mov x2, #16
    mov x8, #63
    svc #0
    mov x15, x0

    /* close(fd) */
    mov x0, x17
    mov x8, #57
    svc #0

    /* Require exact 16-byte read and magic == 0x31474344 ('DCG1') */
    cmp x15, #16
    b.ne .Ldone
    ldr w0, [sp, #208]
    movz w1, #0x4344
    movk w1, #0x3147, lsl #16
    cmp w0, w1
    b.ne .Ldone

    /* Dispatch by action tag */
    cmp w16, #2
    b.eq .Ldo_lofic

    /* Actions 0 & 1: DCG ratio override (requires mode == 1) */
    ldr w0, [sp, #212]
    cmp w0, #1
    b.ne .Ldone
    ldr s0, [sp, #216]
    fcmp s0, s0
    b.vs .Ldone
    fcmp s0, #0.0
    b.le .Ldone
    fmov s1, #1.0
    fcmp s0, s1
    fcsel s0, s1, s0, lt
    fmov s1, #16.0
    fcmp s0, s1
    fcsel s0, s1, s0, gt
    cbz w16, .Lset_s8
    fmov s9, s0
    b .Ldone
.Lset_s8:
    fmov s8, s0
    b .Ldone

.Ldo_lofic:
    /* Action 2: LOFIC min analog gain floor (active when lofic_min >= 1.0f) */
    ldr s0, [sp, #220]
    fcmp s0, s0
    b.vs .Ldone
    fmov s1, #1.0
    fcmp s0, s1
    b.lt .Ldone
    movz w1, #0x417f, lsl #16   /* 15.9375f */
    fmov s1, w1
    fcmp s0, s1
    fcsel s0, s1, s0, gt
    fmov s24, s0
    /* Update saved x11 (w11) to Q7 = clamp(fcvtzu(s0, #7), 0x80, 0x7f8) */
    fcvtzu w0, s0, #7
    mov w1, #0x80
    cmp w0, w1
    csel w0, w1, w0, lo
    mov w1, #0x7f8
    cmp w0, w1
    csel w0, w1, w0, hi
    str x0, [sp, #88]           /* overwrites saved x11 (zero-extended) */

.Ldone:
    ldp q0,  q1,  [sp, #176]
    ldr x9,       [sp, #160]
    msr nzcv, x9
    ldp x29, x30, [sp, #144]
    ldp x16, x17, [sp, #128]
    ldp x14, x15, [sp, #112]
    ldp x12, x13, [sp, #96]
    ldp x10, x11, [sp, #80]
    ldp x8,  x9,  [sp, #64]
    ldp x6,  x7,  [sp, #48]
    ldp x4,  x5,  [sp, #32]
    ldp x2,  x3,  [sp, #16]
    ldp x0,  x1,  [sp, #0]
    add sp, sp, #224
    ret

    .align 3
ctrl_path:
    .asciz "/data/vendor/camera/pandora_dcg_ctrl.bin"
