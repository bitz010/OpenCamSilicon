// SPDX-License-Identifier: GPL-2.0
/*
 * x90_dcg_helper.c - Reversible in-memory IMX989 helper for vivo X90 Pro (PD2242 / MT6985):
 *   1) Mode 20 (CUSTOM16, 4096x3072@30): DCG16 (RAW14, DT=0x2D) for Virtual Camera ID 9
 *   2) Mode 18 (CUSTOM14 -> 4096x3072 Open-Gate 4:3 @ OG_FPS) for Virtual Camera ID 22
 *   3) Mode 7  (CUSTOM3,  4096x2304 16:9 @ OC4K_FPS) for Virtual Camera ID 16
 *
 * Mode 0 (PREVIEW), Mode 1 (CAPTURE), and Mode 2 (NORMAL_VIDEO) stay 100% stock.
 * Unloading restores the sensor tables and any still-identifiable adaptor instances.
 */

#ifndef OG_FPS
#define OG_FPS 80
#endif

#ifndef OC4K_FPS
#define OC4K_FPS 120
#endif

/* The 60 fps 4K preset uses stock mode 7 timing. */
#if OG_FPS != 60 && OG_FPS != 80
#error "OG_FPS must be 60 or 80"
#elif OC4K_FPS != 60 && OC4K_FPS != 80 && OC4K_FPS != 120
#error "OC4K_FPS must be 60, 80, or 120"
#else
#if defined(X90_DCG_PRODUCTION) && (OG_FPS != 80 || OC4K_FPS != 120)
#error "The production helper requires OG_FPS=80 and OC4K_FPS=120"
#endif

#define CHECK_FLL(clock, line, fps, min) \
	_Static_assert(((((clock) / ((line) * (fps))) + 3ULL) & ~3ULL) >= (min) && \
		       ((((clock) / ((line) * (fps))) + 3ULL) & ~3ULL) <= 0xffffULL, \
		       #fps " would clamp or overflow the frame length registers")
CHECK_FLL(4095000000ULL, 13632ULL, OG_FPS, 3072U + 64U);
#if OC4K_FPS > 60
CHECK_FLL(3835000000ULL, 11168ULL, OC4K_FPS, 2304U + 64U);
#endif
#undef CHECK_FLL
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;

struct kprobe;
struct pt_regs {
	u64 regs[31];
	u64 sp;
	u64 pc;
	u64 pstate;
};

extern int _printk(const char *fmt, ...);
extern int register_kprobe(struct kprobe *kp);
extern void unregister_kprobe(struct kprobe *kp);

static inline void my_memcpy(void *dst, const void *src, u64 n)
{
	u8 *d = (u8 *)dst;
	const u8 *s = (const u8 *)src;
	for (u64 i = 0; i < n; i++)
		d[i] = s[i];
}

static inline void my_memset(void *dst, u8 val, u64 n)
{
	u8 *d = (u8 *)dst;
	for (u64 i = 0; i < n; i++)
		d[i] = val;
}

/* Avoid CFI checks on indirect kernel calls */
__attribute__((no_sanitize("cfi"), noinline))
static u64 call_klookup(u64 fn_addr, const char *name)
{
	u64 (*f)(const char *) = (u64 (*)(const char *))fn_addr;
	return f(name);
}

__attribute__((no_sanitize("cfi"), noinline))
static u64 resolve_klookup(void)
{
	u64 kp[32] __attribute__((aligned(16)));
	u64 addr = 0;
	int ret;

	my_memset(kp, 0, sizeof(kp));
	*(const char **)((u8 *)kp + 0x30) = "kallsyms_lookup_name";
	ret = register_kprobe((struct kprobe *)kp);
	if (ret < 0)
		return 0;
	addr = *(u64 *)((u8 *)kp + 0x28);
	unregister_kprobe((struct kprobe *)kp);
	return addr;
}

/* Kernel state tracked for clean undo on unload */
static u64 g_klookup;
static void (*g_sync_rcu)(void);
static long (*g_read_nofault)(void *, const void *, u64);
static u8 g_active;

__attribute__((no_sanitize("cfi"), noinline))
static void wait_rcu(void)
{
	g_sync_rcu();
}

__attribute__((no_sanitize("cfi"), noinline))
static long copy_ctx(long (*fn)(void *, const void *, u64), void *dst, const void *src, u64 size)
{
	return fn(dst, src, size);
}

static u64 g_imx989_entry;

static u8 *g_mode0;
static u8 *g_mode7;
static u8 *g_mode18;
static u8 *g_mode20;
static u16 *g_fd_c16;
static u16 *g_orig_c16_set;
static u32 g_orig_c16_len;
static u32 g_orig_c16_ll, g_orig_c16_fl;
static u32 g_orig_c16_gmin, g_orig_c16_gmax;
static u32 g_orig_c16_0c, g_orig_c16_18, g_orig_c16_1c;
static u32 g_orig_c16_3c, g_orig_c16_44, g_orig_c16_48, g_orig_c16_84;
static u8 g_orig_c16_fmt;
static u8 g_orig_fd_c16[4];
static const u8 fd_offsets[] = { 1, 11, 12, 13 };

/* Saved originals for mode 7 (4K+ OC) and mode 18 (Open-Gate 4:3) */
static u64 g_orig_m7_set, g_orig_m18_set;
static u32 g_orig_m7_len, g_orig_m18_len, g_orig_m7_fl;
static u16 g_orig_m7_fps;
static u8 g_orig_m18_fields[0xd8 - 0x0c];
static u32 g_og_fl;
static u32 g_oc4k_fl;

struct adaptor_snap {
	u8 *ctx;
	u32 orig_m18_fl, orig_m18_fps, orig_m7_fl, orig_m7_fps, orig_mbus;
	u32 applied_mbus;
	u8 modes_saved, mbus_saved, mbus_modified;
};

#define ADAPTOR_SLOTS 4U
#define ADAPTOR_MODE_WORDS (0x60U / sizeof(u32))
static struct adaptor_snap g_adaptors[ADAPTOR_SLOTS];
static u8 g_adaptor_lock;

/* The open-gate mode also inherits preview geometry and other mode fields. */
static struct {
	u32 original[ADAPTOR_MODE_WORDS];
	u32 patched[ADAPTOR_MODE_WORDS];
	u32 changed;
} g_am18[ADAPTOR_SLOTS];

/* Mode register tables */
/* 346 stock custom16 words + 6 (0x3170..0x3172) + 16 (dcg_companion) = 368 */
static u16 g_dcg_c16[346 + 6 + 16] __attribute__((aligned(8)));
/* 350 stock preview words for Open-Gate 4:3 4096x3072 @ OG_FPS */
static u16 g_og_c14[350] __attribute__((aligned(8)));
/* 338 stock custom3 words for 4K+ 4096x2304 @ OC4K_FPS */
static u16 g_oc4k_c3[338] __attribute__((aligned(8)));

static const u16 dcg_companion[16] = {
	0x7533, 0x01,
	0xb804, 0x00, 0xb805, 0x93,
	0xb83c, 0x00, 0xb83d, 0x9d,
	0xb874, 0x00, 0xb875, 0xa7,
	0x7533, 0x00,
};

static u64 g_kp_vcinfo[32] __attribute__((aligned(16)));
static u64 g_kp_open[32] __attribute__((aligned(16)));
static u64 g_kp_enum_fi[32] __attribute__((aligned(16)));
static u64 g_kp_pad_get[32] __attribute__((aligned(16)));
static u64 g_kp_pad_set[32] __attribute__((aligned(16)));
static u64 g_kp_enum_mbus[32] __attribute__((aligned(16)));
static u64 g_kp_frame_desc[32] __attribute__((aligned(16)));
static u64 g_kp_gain[32] __attribute__((aligned(16)));
static int g_kp_vcinfo_reg;
static int g_kp_open_reg;
static int g_kp_enum_fi_reg;
static int g_kp_pad_get_reg;
static int g_kp_pad_set_reg;
static int g_kp_enum_mbus_reg;
static int g_kp_frame_desc_reg;
static int g_kp_gain_reg;
static int g_vc_hits;
static int g_fmt_hits;
static int g_fd_hits;
static int g_gain_hits;

static void lock_adaptors(void)
{
	while (__atomic_test_and_set(&g_adaptor_lock, __ATOMIC_ACQUIRE))
		__asm__ volatile("yield");
}

static void unlock_adaptors(void)
{
	__atomic_clear(&g_adaptor_lock, __ATOMIC_RELEASE);
}

/* Caller holds g_adaptor_lock. An untracked instance must stay untouched. */
static struct adaptor_snap *adaptor_snapshot(u8 *ctx)
{
	for (u32 i = 0; i < ADAPTOR_SLOTS; i++) {
		struct adaptor_snap *snap = &g_adaptors[i];

		if (!snap->ctx || snap->ctx == ctx) {
			snap->ctx = ctx;
			return snap;
		}
	}
	return 0;
}

static void sync_adaptor_modes(u8 *ctx)
{
	const u32 *am0 = (const u32 *)(ctx + 0xfd8);
	u32 *am7 = (u32 *)(ctx + 0xfd8 + 7U * 0x60U);
	u32 *am18 = (u32 *)(ctx + 0xfd8 + 18U * 0x60U);
	u32 mode_cnt = *(const u32 *)(ctx + 0x1b28);
	struct adaptor_snap *snap;
	u32 slot;

	if (mode_cnt < 21U || mode_cnt > 32U || *am0 != 0U || *am7 != 7U || *am18 != 18U)
		return;

	snap = adaptor_snapshot(ctx);
	if (!snap || snap->modes_saved)
		return;

	slot = (u32)(snap - g_adaptors);
	snap->orig_m18_fl = am18[0x08 / sizeof(u32)];
	snap->orig_m18_fps = am18[0x1c / sizeof(u32)];
	snap->orig_m7_fl = am7[0x08 / sizeof(u32)];
	snap->orig_m7_fps = am7[0x1c / sizeof(u32)];
	snap->modes_saved = 1;

	for (u32 i = 1; i < ADAPTOR_MODE_WORDS; i++) {
		u32 value = am0[i];

		if (i == 0x08 / sizeof(u32))
			value = g_og_fl;
		else if (i == 0x1c / sizeof(u32))
			value = (u32)(OG_FPS * 10);

		if (am18[i] != value) {
			g_am18[slot].original[i] = am18[i];
			g_am18[slot].patched[i] = value;
			g_am18[slot].changed |= 1U << i;
			am18[i] = value;
		}
	}
	if (OC4K_FPS > 60) {
		am7[0x08 / sizeof(u32)] = g_oc4k_fl;
		am7[0x1c / sizeof(u32)] = (u32)(OC4K_FPS * 10);
	}
}

static int gain_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	const u8 *ctx = (const u8 *)regs->regs[0];
	(void)kp;

	if (__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) &&
	    (u64)ctx >= 0xffff000000000000ULL &&
	    *(const u64 *)(ctx + 0x6d0) == (u64)g_mode0 &&
	    *(const u32 *)(ctx + 0x258) == 20U &&
	    *(const u32 *)(ctx + 0x5c0) >= 16384U) {
		u64 req = (u32)regs->regs[1];
		u64 hcg = req * 16ULL;

		if (hcg < 16384ULL)
			hcg = 16384ULL;
		if (hcg > 65536ULL)
			hcg = 65536ULL;
		regs->regs[1] = hcg;
		__atomic_add_fetch(&g_gain_hits, 1, __ATOMIC_RELAXED);
	}
	return 0;
}

static int vcinfo_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	(void)kp;
	if (__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) && (u32)regs->regs[3] == 0x2dU) {
		int hits = __atomic_add_fetch(&g_vc_hits, 1, __ATOMIC_RELAXED);

		regs->regs[9] = 2;
		if (hits <= 6)
			_printk("\x01" "6x90_dcg_helper: allowed CSI dt=0x2d in vcinfo (hits=%d)\n", hits);
	}
	return 0;
}

static int current_scene(const u8 *ctx, u32 *scene)
{
	u64 first = (u64)(ctx + 0xfd8);
	u64 cur = *(const volatile u64 *)(ctx + 0x1b18);
	u64 offset = cur - first;

	if (offset >= 21U * 0x60U || offset % 0x60U)
		return 0;
	*scene = *(const u32 *)cur;
	return *scene < 21U;
}

static int pad_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	u64 sd = regs->regs[0];
	u64 arg2 = regs->regs[2];
	int open = (void *)kp == (void *)g_kp_open;
	int set = (void *)kp == (void *)g_kp_pad_set;
	int get = (void *)kp == (void *)g_kp_pad_get;
	u8 *ctx;
	u32 scene, target, original;
	int hits, updated = 0;

	if (!__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) ||
	    sd < 0xffff000000000040ULL)
		return 0;
	ctx = (u8 *)(sd - 0x40);
	if (*(const u64 *)(ctx + 0x8a8) != g_imx989_entry)
		return 0;

	hits = __atomic_add_fetch(&g_fmt_hits, 1, __ATOMIC_RELAXED);
	if (!open && (!(set || get) || arg2 < 0xffff000000000000ULL || *(const u32 *)arg2 == 0U))
		return 0;

	lock_adaptors();
	if (open || set)
		sync_adaptor_modes(ctx);
	if (open)
		goto unlock;

	if (set) {
		u32 code = *(const u32 *)(arg2 + 0x10);

		if (((code >> 28) & 0xfU) == 1U)
			scene = (code >> 16) & 0xffU;
		else if ((code & 0xffffU) == 0x301cU)
			scene = 20U;
		else if (!current_scene(ctx, &scene))
			goto unlock;
	} else if (!current_scene(ctx, &scene)) {
		goto unlock;
	}

	target = scene == 20U ? 0x301cU : 0x300fU;
	original = *(u32 *)(ctx + 0x1c64);
	if (original != target) {
		struct adaptor_snap *snap = adaptor_snapshot(ctx);

		if (snap) {
			if (!snap->mbus_saved) {
				snap->orig_mbus = original;
				snap->mbus_saved = 1;
			}
			*(u32 *)(ctx + 0x1c64) = target;
			snap->applied_mbus = target;
			snap->mbus_modified = 1;
			updated = 1;
		}
	}

unlock:
	unlock_adaptors();
	if (updated && hits <= 12)
		_printk("\x01" "6x90_dcg_helper: set adaptor mbus -> 0x%x (hits=%d)\n", target, hits);
	return 0;
}

static int fd_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	u64 subdrv_ctx = regs->regs[0];
	u32 scen = (u32)regs->regs[1];
	(void)kp;

	if (__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) && subdrv_ctx >= 0xffff000000000000ULL &&
	    *(const u64 *)(subdrv_ctx + 0x6d0) == (u64)g_mode0 && scen == 20U) {
		int hits = __atomic_add_fetch(&g_fd_hits, 1, __ATOMIC_RELAXED);

		if (hits <= 6) {
			_printk("\x01" "6x90_dcg_helper: common_get_frame_desc scen=%u dt=0x%02x pdaf_dt=0x%02x\n",
				scen, g_fd_c16 ? ((u8 *)g_fd_c16)[1] : 0,
				g_fd_c16 ? ((u8 *)g_fd_c16)[11] : 0);
		}
	}
	return 0;
}

static int patch_reg_pair(u16 *tbl, u32 pair_idx, u16 reg, u8 val)
{
	if (tbl[pair_idx * 2] != reg) {
		_printk("\x01" "3x90_dcg_helper: reg mismatch at pair %u: got 0x%04x expected 0x%04x\n",
			pair_idx, tbl[pair_idx * 2], reg);
		return -22;
	}
	tbl[pair_idx * 2 + 1] = val;
	return 0;
}

static int prepare_dcg_tables(void)
{
	u16 *prev_set = (u16 *)call_klookup(g_klookup, "imx989pd2242_preview_setting");
	u16 *c3_set   = (u16 *)call_klookup(g_klookup, "imx989pd2242_custom3_setting");
	u16 *c14_set  = (u16 *)call_klookup(g_klookup, "imx989pd2242_custom14_setting");
	u16 *c16_set  = (u16 *)call_klookup(g_klookup, "imx989pd2242_custom16_setting");
	u64 entry     = call_klookup(g_klookup, "imx989pd2242_mipi_raw_entry");
	u8 *m0, *m7, *m18, *m20;
	u16 *fdc16;
	u32 og_fl, og_exp, oc4k_fl, oc4k_exp;
	int err = 0;

	if (!prev_set || !c3_set || !c14_set || !c16_set || !entry) {
		_printk("\x01" "3x90_dcg_helper: imx989 symbol lookup failed (%px %px %px %px %llx)\n",
			prev_set, c3_set, c14_set, c16_set, entry);
		return -2;
	}
	if ((u64)c16_set - (u64)prev_set != 0x397a) {
		_printk("\x01" "3x90_dcg_helper: unexpected custom16 delta 0x%llx\n",
			(u64)c16_set - (u64)prev_set);
		return -22;
	}

	m0  = (u8 *)prev_set - 0x11e8;
	m7  = m0 + 7  * 0xd8;
	m18 = m0 + 18 * 0xd8;
	m20 = m0 + 20 * 0xd8;
	fdc16 = (u16 *)((u8 *)prev_set + 0x3c2e);

	if (*(u64 *)(m0 + 0x00) != (u64)prev_set || *(u32 *)(m0 + 0x08) != 350 ||
	    *(u64 *)(m7 + 0x00) != (u64)c3_set   || *(u32 *)(m7 + 0x08) != 338 ||
	    *(u64 *)(m18 + 0x00) != (u64)c14_set || *(u32 *)(m18 + 0x08) != 346 ||
	    *(u64 *)(m20 + 0x00) != (u64)c16_set || *(u32 *)(m20 + 0x08) != 346 ||
	    *(u64 *)(m20 + 0xb0) != (u64)fdc16 || ((u8 *)fdc16)[1] != 0x2b) {
		_printk("\x01" "3x90_dcg_helper: mode verification failed (m7=%u m18=%u m20=%u)\n",
			*(u32 *)(m7 + 0x08), *(u32 *)(m18 + 0x08), *(u32 *)(m20 + 0x08));
		return -22;
	}

	g_imx989_entry = entry;
	g_mode0  = m0;
	g_mode7  = m7;
	g_mode18 = m18;
	g_mode20 = m20;
	g_fd_c16 = fdc16;
	g_orig_c16_set = c16_set;
	g_orig_c16_len = *(u32 *)(m20 + 0x08);
	g_orig_c16_ll = *(u32 *)(m20 + 0x28);
	g_orig_c16_fl = *(u32 *)(m20 + 0x2c);
	g_orig_c16_fmt = *(u8 *)(m20 + 0xbc);
	g_orig_c16_gmin = *(u32 *)(m20 + 0xc0);
	g_orig_c16_gmax = *(u32 *)(m20 + 0xc4);
	g_orig_c16_0c = *(u32 *)(m20 + 0x0c);
	g_orig_c16_18 = *(u32 *)(m20 + 0x18);
	g_orig_c16_1c = *(u32 *)(m20 + 0x1c);
	g_orig_c16_3c = *(u32 *)(m20 + 0x3c);
	g_orig_c16_44 = *(u32 *)(m20 + 0x44);
	g_orig_c16_48 = *(u32 *)(m20 + 0x48);
	g_orig_c16_84 = *(u32 *)(m20 + 0x84);

	/* 1) Prepare mode 20 (CUSTOM16) DCG16 (RAW14, 16:1) */
	my_memcpy(g_dcg_c16, c16_set, 346 * sizeof(u16));
	err |= patch_reg_pair(g_dcg_c16, 0, 0x0112, 0x0e);
	err |= patch_reg_pair(g_dcg_c16, 1, 0x0113, 0x0e);
	err |= patch_reg_pair(g_dcg_c16, 3, 0x0342, 0xa5);
	err |= patch_reg_pair(g_dcg_c16, 4, 0x0343, 0xa0);
	err |= patch_reg_pair(g_dcg_c16, 6, 0x0340, 0x0c);
	err |= patch_reg_pair(g_dcg_c16, 7, 0x0341, 0x94);
	err |= patch_reg_pair(g_dcg_c16, 24, 0x321c, 0x02);
	err |= patch_reg_pair(g_dcg_c16, 51, 0x3805, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 56, 0x3890, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 57, 0x3891, 0x3c);
	err |= patch_reg_pair(g_dcg_c16, 58, 0x3894, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 59, 0x3895, 0x38);
	err |= patch_reg_pair(g_dcg_c16, 60, 0x3896, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 61, 0x3897, 0x6c);
	err |= patch_reg_pair(g_dcg_c16, 62, 0x389a, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 63, 0x389b, 0x70);
	err |= patch_reg_pair(g_dcg_c16, 64, 0x38a0, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 65, 0x38a1, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 66, 0x38a2, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 67, 0x38a3, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 68, 0x38b8, 0x01);
	err |= patch_reg_pair(g_dcg_c16, 69, 0x38b9, 0x18);
	err |= patch_reg_pair(g_dcg_c16, 74, 0x38c0, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 75, 0x38c1, 0x0a);
	err |= patch_reg_pair(g_dcg_c16, 108, 0x0202, 0x0c);
	err |= patch_reg_pair(g_dcg_c16, 109, 0x0203, 0x64);
	err |= patch_reg_pair(g_dcg_c16, 116, 0x0204, 0x3c);
	err |= patch_reg_pair(g_dcg_c16, 117, 0x0205, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 161, 0x3087, 0x32);
	g_dcg_c16[346] = 0x3170; g_dcg_c16[347] = 0x01;
	g_dcg_c16[348] = 0x3171; g_dcg_c16[349] = 0x00;
	g_dcg_c16[350] = 0x3172; g_dcg_c16[351] = 0x10;
	my_memcpy(g_dcg_c16 + 352, dcg_companion, sizeof(dcg_companion));

	/* 2) Prepare mode 18 (CUSTOM14) -> Open-Gate 4:3 4096x3072 @ OG_FPS */
	og_fl = (u32)(((4095000000ULL / (13632ULL * (u64)OG_FPS)) + 3ULL) & ~3ULL);
	if (og_fl < 3072U + 64U)
		og_fl = 3072U + 64U;
	og_exp = (og_fl - 48U) & ~3U;
	g_og_fl = og_fl;

	my_memcpy(g_og_c14, prev_set, 350 * sizeof(u16));
	err |= patch_reg_pair(g_og_c14, 6,   0x0340, (u8)((og_fl >> 8) & 0xffU));
	err |= patch_reg_pair(g_og_c14, 7,   0x0341, (u8)(og_fl & 0xffU));
	err |= patch_reg_pair(g_og_c14, 108, 0x0202, (u8)((og_exp >> 8) & 0xffU));
	err |= patch_reg_pair(g_og_c14, 109, 0x0203, (u8)(og_exp & 0xffU));

	/* 3) Prepare mode 7 (CUSTOM3) -> 4K+ 4096x2304 @ OC4K_FPS */
	if (OC4K_FPS <= 60) {
		oc4k_fl = 5720U;
	} else {
		oc4k_fl = (u32)(((3835000000ULL / (11168ULL * (u64)OC4K_FPS)) + 3ULL) & ~3ULL);
		if (oc4k_fl < 2304U + 64U)
			oc4k_fl = 2304U + 64U;
	}
	oc4k_exp = (oc4k_fl - 48U) & ~3U;
	g_oc4k_fl = oc4k_fl;

	my_memcpy(g_oc4k_c3, c3_set, 338 * sizeof(u16));
	err |= patch_reg_pair(g_oc4k_c3, 6,   0x0340, (u8)((oc4k_fl >> 8) & 0xffU));
	err |= patch_reg_pair(g_oc4k_c3, 7,   0x0341, (u8)(oc4k_fl & 0xffU));
	err |= patch_reg_pair(g_oc4k_c3, 108, 0x0202, (u8)((oc4k_exp >> 8) & 0xffU));
	err |= patch_reg_pair(g_oc4k_c3, 109, 0x0203, (u8)(oc4k_exp & 0xffU));

	if (err)
		return -22;

	g_orig_m18_set = *(u64 *)m18;
	g_orig_m18_len = *(u32 *)(m18 + 0x08);
	my_memcpy(g_orig_m18_fields, m18 + 0x0c, sizeof(g_orig_m18_fields));
	if (OC4K_FPS > 60) {
		g_orig_m7_set = *(u64 *)m7;
		g_orig_m7_len = *(u32 *)(m7 + 0x08);
		g_orig_m7_fl = *(u32 *)(m7 + 0x2c);
		g_orig_m7_fps = *(u16 *)(m7 + 0x30);
	}
	for (u32 i = 0; i < sizeof(fd_offsets); i++)
		g_orig_fd_c16[i] = ((u8 *)fdc16)[fd_offsets[i]];

	return 0;
}

static void publish_dcg_tables(void)
{
	u8 *m0 = g_mode0, *m7 = g_mode7, *m18 = g_mode18, *m20 = g_mode20;
	u8 *fdc16 = (u8 *)g_fd_c16;

	/* Keep table pointers and lengths as independent single-copy stores. */
	*(volatile u64 *)(m20 + 0x00) = (u64)g_dcg_c16;
	*(u32 *)(m20 + 0x0c) = *(u32 *)(m0 + 0x0c);
	*(u32 *)(m20 + 0x18) = *(u32 *)(m0 + 0x18);
	*(u32 *)(m20 + 0x1c) = *(u32 *)(m0 + 0x1c);
	*(u32 *)(m20 + 0x28) = 42400;
	*(u32 *)(m20 + 0x2c) = 3220;
	*(u32 *)(m20 + 0x3c) = *(u32 *)(m0 + 0x3c);
	*(u32 *)(m20 + 0x44) = *(u32 *)(m0 + 0x44);
	*(u32 *)(m20 + 0x48) = *(u32 *)(m0 + 0x48);
	*(u32 *)(m20 + 0x84) = *(u32 *)(m0 + 0x84);
	*(u8 *)(m20 + 0xbc) = 0x17;
	*(u32 *)(m20 + 0xc0) = 1024U;
	*(u32 *)(m20 + 0xc4) = 4096U;
	((u8 *)fdc16)[1] = 0x2d;
	((u8 *)fdc16)[11] = 0x32;
	((u8 *)fdc16)[12] = 10;
	((u8 *)fdc16)[13] = 0x03;

	/* Leave the old length in place while copying the preview fields. */
	my_memcpy(m18 + 0x0c, m0 + 0x0c, 0xd8 - 0x0c);
	*(volatile u64 *)(m18 + 0x00) = (u64)g_og_c14;
	*(u32 *)(m18 + 0x0c) = 0U;
	*(u64 *)(m18 + 0x10) = 0ULL;
	*(u32 *)(m18 + 0x18) = 0U;
	*(u32 *)(m18 + 0x2c) = g_og_fl;
	*(u16 *)(m18 + 0x30) = (u16)(OG_FPS * 10);
	if (OC4K_FPS > 60) {
		*(volatile u64 *)(m7 + 0x00) = (u64)g_oc4k_c3;
		*(u32 *)(m7 + 0x2c) = g_oc4k_fl;
		*(u16 *)(m7 + 0x30) = (u16)(OC4K_FPS * 10);
	}

	__asm__ volatile("dmb ish" ::: "memory");
	/* Drain RCU readers that could have sampled the original pointers. */
	wait_rcu();
	__atomic_store_n(&g_active, 1, __ATOMIC_RELEASE);
	*(volatile u32 *)(m20 + 0x08) = sizeof(g_dcg_c16) / sizeof(g_dcg_c16[0]);
	*(volatile u32 *)(m18 + 0x08) = 350U;
	if (OC4K_FPS > 60)
		*(volatile u32 *)(m7 + 0x08) = 338U;
}

__attribute__((no_sanitize("cfi"), noinline))
static int reg_kp(void *kp_buf, const char *sym, int (*handler)(struct kprobe *, struct pt_regs *), int *flag)
{
	u8 *kp = (u8 *)kp_buf;
	u64 addr = call_klookup(g_klookup, sym);
	int ret;

	if (!addr) {
		_printk("\x01" "4x90_dcg_helper: symbol %s not found for kprobe\n", sym);
		return -2;
	}
	my_memset(kp, 0, 256);
	*(u64 *)(kp + 0x28) = addr;
	*(int (**)(struct kprobe *, struct pt_regs *))(kp + 0x40) = handler;
	ret = register_kprobe((struct kprobe *)kp);
	if (ret == 0)
		*flag = 1;
	else
		_printk("\x01" "3x90_dcg_helper: kprobe %s failed %d\n", sym, ret);
	return ret;
}

static void unregister_probes(void)
{
	if (g_kp_gain_reg) {
		unregister_kprobe((struct kprobe *)g_kp_gain);
		g_kp_gain_reg = 0;
	}
	if (g_kp_vcinfo_reg) {
		unregister_kprobe((struct kprobe *)g_kp_vcinfo);
		g_kp_vcinfo_reg = 0;
	}
	if (g_kp_frame_desc_reg) {
		unregister_kprobe((struct kprobe *)g_kp_frame_desc);
		g_kp_frame_desc_reg = 0;
	}
	if (g_kp_enum_mbus_reg) {
		unregister_kprobe((struct kprobe *)g_kp_enum_mbus);
		g_kp_enum_mbus_reg = 0;
	}
	if (g_kp_pad_set_reg) {
		unregister_kprobe((struct kprobe *)g_kp_pad_set);
		g_kp_pad_set_reg = 0;
	}
	if (g_kp_pad_get_reg) {
		unregister_kprobe((struct kprobe *)g_kp_pad_get);
		g_kp_pad_get_reg = 0;
	}
	if (g_kp_enum_fi_reg) {
		unregister_kprobe((struct kprobe *)g_kp_enum_fi);
		g_kp_enum_fi_reg = 0;
	}
	if (g_kp_open_reg) {
		unregister_kprobe((struct kprobe *)g_kp_open);
		g_kp_open_reg = 0;
	}
}

static void restore_ctx_word(u32 *field, u32 patched, u32 original)
{
	u32 current;

	if (original != patched &&
	    !copy_ctx(g_read_nofault, &current, field, sizeof(current)) && current == patched)
		__atomic_compare_exchange_n(field, &current, original, 0,
					    __ATOMIC_ACQ_REL, __ATOMIC_RELAXED);
}

static void restore_adaptors(void)
{
	/* Probes have been drained. The vendor exposes no ctx reference to pin here. */
	for (u32 i = 0; i < ADAPTOR_SLOTS; i++) {
		const struct adaptor_snap *snap = &g_adaptors[i];
		u8 *ctx = snap->ctx;
		u64 entry;
		u32 *am7, *am18, scene;

		if ((u64)ctx < 0xffff000000000000ULL ||
		    copy_ctx(g_read_nofault, &entry, ctx + 0x8a8, sizeof(entry)) ||
		    entry != g_imx989_entry)
			continue;

		if (snap->mbus_modified)
			restore_ctx_word((u32 *)(ctx + 0x1c64), snap->applied_mbus, snap->orig_mbus);

		if (!snap->modes_saved)
			continue;
		am7 = (u32 *)(ctx + 0xfd8 + 7U * 0x60U);
		am18 = (u32 *)(ctx + 0xfd8 + 18U * 0x60U);
		if (OC4K_FPS > 60 && !copy_ctx(g_read_nofault, &scene, am7, sizeof(scene)) && scene == 7U) {
			restore_ctx_word(am7 + 0x08 / sizeof(u32), g_oc4k_fl, snap->orig_m7_fl);
			restore_ctx_word(am7 + 0x1c / sizeof(u32), (u32)(OC4K_FPS * 10), snap->orig_m7_fps);
		}
		if (copy_ctx(g_read_nofault, &scene, am18, sizeof(scene)) || scene != 18U)
			continue;
		for (u32 word = 1; word < ADAPTOR_MODE_WORDS; word++) {
			u32 original = g_am18[i].original[word];

			if (!(g_am18[i].changed & (1U << word)))
				continue;
			if (word == 0x08 / sizeof(u32))
				original = snap->orig_m18_fl;
			else if (word == 0x1c / sizeof(u32))
				original = snap->orig_m18_fps;
			restore_ctx_word(am18 + word, g_am18[i].patched[word], original);
		}
	}
}

static void restore_tables(void)
{
	u8 *m20 = g_mode20;

	*(volatile u32 *)(m20 + 0x08) = g_orig_c16_len;
	*(volatile u32 *)(g_mode18 + 0x08) = g_orig_m18_len;
	if (OC4K_FPS > 60)
		*(volatile u32 *)(g_mode7 + 0x08) = g_orig_m7_len;
	__asm__ volatile("dmb ish" ::: "memory");
	/* Drain readers that could have sampled the enlarged lengths. */
	wait_rcu();

	*(volatile u64 *)(m20 + 0x00) = (u64)g_orig_c16_set;
	*(volatile u64 *)(g_mode18 + 0x00) = g_orig_m18_set;
	my_memcpy(g_mode18 + 0x0c, g_orig_m18_fields, sizeof(g_orig_m18_fields));
	if (OC4K_FPS > 60) {
		*(volatile u64 *)(g_mode7 + 0x00) = g_orig_m7_set;
		*(u32 *)(g_mode7 + 0x2c) = g_orig_m7_fl;
		*(u16 *)(g_mode7 + 0x30) = g_orig_m7_fps;
	}
	*(u32 *)(m20 + 0x0c) = g_orig_c16_0c;
	*(u32 *)(m20 + 0x18) = g_orig_c16_18;
	*(u32 *)(m20 + 0x1c) = g_orig_c16_1c;
	*(u32 *)(m20 + 0x28) = g_orig_c16_ll;
	*(u32 *)(m20 + 0x2c) = g_orig_c16_fl;
	*(u32 *)(m20 + 0x3c) = g_orig_c16_3c;
	*(u32 *)(m20 + 0x44) = g_orig_c16_44;
	*(u32 *)(m20 + 0x48) = g_orig_c16_48;
	*(u32 *)(m20 + 0x84) = g_orig_c16_84;
	*(u8 *)(m20 + 0xbc) = g_orig_c16_fmt;
	*(u32 *)(m20 + 0xc0) = g_orig_c16_gmin;
	*(u32 *)(m20 + 0xc4) = g_orig_c16_gmax;
	for (u32 i = 0; i < sizeof(fd_offsets); i++)
		((u8 *)g_fd_c16)[fd_offsets[i]] = g_orig_fd_c16[i];

	wait_rcu();
}

__attribute__((no_sanitize("cfi"), visibility("default")))
int init_module(void)
{
	u64 vcinfo;
	int ret;

	g_klookup = resolve_klookup();
	if (!g_klookup) {
		_printk("\x01" "3x90_dcg_helper: kallsyms_lookup_name failed\n");
		return -22;
	}

	g_sync_rcu = (void (*)(void))call_klookup(g_klookup, "synchronize_rcu");
	g_read_nofault = (long (*)(void *, const void *, u64))call_klookup(g_klookup, "copy_from_kernel_nofault");
	if (!g_sync_rcu || !g_read_nofault) {
		_printk("\x01" "3x90_dcg_helper: missing RCU or nofault copy helpers\n");
		return -2;
	}

	ret = prepare_dcg_tables();
	if (ret < 0)
		return ret;

	vcinfo = call_klookup(g_klookup, "mtk_cam_seninf_get_vcinfo");
	if (!vcinfo) {
		_printk("\x01" "3x90_dcg_helper: missing vcinfo\n");
		return -2;
	}

	if (*(u32 *)(vcinfo + 0x1cc) != 0x7100093f) {
		_printk("\x01" "3x90_dcg_helper: unexpected vcinfo+0x1cc insn 0x%08x\n",
			*(u32 *)(vcinfo + 0x1cc));
		return -22;
	}

	my_memset(g_kp_vcinfo, 0, sizeof(g_kp_vcinfo));
	*(u64 *)((u8 *)g_kp_vcinfo + 0x28) = vcinfo + 0x1cc;
	*(int (**)(struct kprobe *, struct pt_regs *))((u8 *)g_kp_vcinfo + 0x40) = vcinfo_pre_handler;
	ret = register_kprobe((struct kprobe *)g_kp_vcinfo);
	if (ret < 0) {
		_printk("\x01" "3x90_dcg_helper: vcinfo kprobe failed %d\n", ret);
		return ret;
	}
	g_kp_vcinfo_reg = 1;

	ret = reg_kp(g_kp_gain, "imgsensor:set_gain", gain_pre_handler, &g_kp_gain_reg);
	if (ret < 0)
		goto fail;
	ret = reg_kp(g_kp_open, "imgsensor_open", pad_pre_handler, &g_kp_open_reg);
	if (ret < 0)
		goto fail;
	ret = reg_kp(g_kp_enum_fi, "imgsensor_enum_frame_interval", pad_pre_handler, &g_kp_enum_fi_reg);
	if (ret < 0)
		goto fail;
	ret = reg_kp(g_kp_enum_mbus, "imgsensor_enum_mbus_code", pad_pre_handler, &g_kp_enum_mbus_reg);
	if (ret < 0)
		goto fail;
	ret = reg_kp(g_kp_pad_set, "imgsensor_set_pad_format", pad_pre_handler, &g_kp_pad_set_reg);
	if (ret < 0)
		goto fail;
	ret = reg_kp(g_kp_pad_get, "imgsensor_get_pad_format", pad_pre_handler, &g_kp_pad_get_reg);
	if (ret < 0)
		goto fail;

	if (reg_kp(g_kp_frame_desc, "common_get_frame_desc", fd_pre_handler, &g_kp_frame_desc_reg) < 0)
		_printk("\x01" "4x90_dcg_helper: optional frame descriptor diagnostics unavailable\n");

	publish_dcg_tables();
	_printk("\x01" "6x90_dcg_helper: active DCG16(m20 dt=0x%02x) + OG4:3(m18 %dfps fl=%u) + 4K+OC(m7 %dfps fl=%u)\n",
		((u8 *)g_fd_c16)[1], OG_FPS, g_og_fl, OC4K_FPS, g_oc4k_fl);
	return 0;

fail:
	unregister_probes();
	return ret;
}

__attribute__((no_sanitize("cfi"), visibility("default")))
void cleanup_module(void)
{
	unregister_probes();
	wait_rcu();
	restore_tables();
	restore_adaptors();
	_printk("\x01" "6x90_dcg_helper: restored m7/m18/m20 stock & unloaded (vc=%d fmt=%d fd=%d gain=%d)\n",
		__atomic_load_n(&g_vc_hits, __ATOMIC_RELAXED), __atomic_load_n(&g_fmt_hits, __ATOMIC_RELAXED),
		__atomic_load_n(&g_fd_hits, __ATOMIC_RELAXED), __atomic_load_n(&g_gain_hits, __ATOMIC_RELAXED));
}

void *__keep_for_cfi[7] = {
	(void *)init_module,
	(void *)cleanup_module,
	(void *)vcinfo_pre_handler,
	(void *)pad_pre_handler,
	(void *)fd_pre_handler,
	(void *)gain_pre_handler,
	(void *)call_klookup
};
