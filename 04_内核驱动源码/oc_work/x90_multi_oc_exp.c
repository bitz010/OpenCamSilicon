// SPDX-License-Identifier: GPL-2.0
/*
 * x90_multi_oc_exp.c - Reversible, freestanding multi-sensor OC experimental LKM
 * for vivo X90 Pro (PD2242 / MT6985 / imgsensor.ko).
 *
 * Supports ALL 4 physical sensors without colliding with x90_dcg_helper1.ko:
 *   EXP_SENSOR=0 : IMX989 (C-PHY 3-trio, modes 0..20, excluding 7/18/20)
 *   EXP_SENSOR=1 : IMX758 (D-PHY 4-lane, modes 0..13, + optional 8K/5.7K crop on mode 9)
 *   EXP_SENSOR=2 : IMX663 (D-PHY 4-lane, modes 0..19)
 *   EXP_SENSOR=3 : S5KGD2 (D-PHY 4-lane, modes 0..10, 16-bit I2C values)
 *
 * Unloading (`rmmod x90_multi_oc_exp`) drains RCU and restores 100% of modified
 * mode_struct, frame_desc, and adaptor_ctx fields back to stock.
 */

#ifndef EXP_SENSOR
#define EXP_SENSOR 0
#endif
#ifndef EXP_MODE
#define EXP_MODE 12
#endif
#ifndef EXP_FPS
#define EXP_FPS 60
#endif
#ifndef EXP_IVT
#define EXP_IVT 0
#endif
#ifndef EXP_IVT_DIV
#define EXP_IVT_DIV 0
#endif
#ifndef EXP_IVT_PREDIV
#define EXP_IVT_PREDIV 0
#endif
#ifndef EXP_OP
#define EXP_OP 0
#endif
#ifndef EXP_OP_DIV
#define EXP_OP_DIV 0
#endif
#ifndef EXP_LLP
#define EXP_LLP 0
#endif
#ifndef EXP_CROP_W
#define EXP_CROP_W 0
#endif
#ifndef EXP_CROP_H
#define EXP_CROP_H 0
#endif
#ifndef EXP_FORCE_FPS
#define EXP_FORCE_FPS 1
#endif
#ifndef EXP_IMX758_FAST_DPHY
#define EXP_IMX758_FAST_DPHY 0
#endif
#ifndef EXP_IMX758_M12_READOUT
#define EXP_IMX758_M12_READOUT 0
#endif
#ifndef EXP_IMX758_CPHY
#define EXP_IMX758_CPHY 0
#endif
#ifndef EXP_KEEP_HAL_FPS
#define EXP_KEEP_HAL_FPS 1
#endif
#ifndef EXP_ALLOW_DCG_M20
#define EXP_ALLOW_DCG_M20 0
#endif
#ifndef EXP_FLL
#define EXP_FLL 0
#endif

_Static_assert(EXP_SENSOR >= 0 && EXP_SENSOR <= 3, "EXP_SENSOR must be 0..3");
_Static_assert(EXP_FPS >= 5 && EXP_FPS <= 480, "EXP_FPS out of range");
_Static_assert(!(EXP_SENSOR == 0 && (EXP_MODE == 7 || EXP_MODE == 18 || (EXP_MODE == 20 && !EXP_ALLOW_DCG_M20))),
	       "Do not collide with x90_dcg_helper1.ko IMX989 modes 7/18 (or 20 without EXP_ALLOW_DCG_M20=1)");
_Static_assert((EXP_CROP_W == 0 && EXP_CROP_H == 0) ||
	       (EXP_SENSOR == 1 && EXP_MODE == 9 && (EXP_CROP_W % 4) == 0 && (EXP_CROP_H % 4) == 0 &&
		EXP_CROP_W >= 1920 && EXP_CROP_W <= 8192 && EXP_CROP_H >= 1080 && EXP_CROP_H <= 6144),
	       "EXP_CROP_W/H only supported for IMX758 mode 9 with 4-pixel alignment");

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

	my_memset(kp, 0, sizeof(kp));
	*(const char **)((u8 *)kp + 0x30) = "kallsyms_lookup_name";
	if (register_kprobe((struct kprobe *)kp) < 0)
		return 0;
	addr = *(u64 *)((u8 *)kp + 0x28);
	unregister_kprobe((struct kprobe *)kp);
	return addr;
}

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

/* Target sensor & mode state */
static u64 g_entry;
static u8 *g_mode0;
static u8 *g_mode_ptr;
static u32 g_mode_cnt;
static u8 g_orig_mode[0xd8];
static u16 *g_fd_ptr;
static u16 g_orig_fd_w;
static u16 g_orig_fd_h;
static u8 g_fd_modified;

static u16 g_patched_tbl[512] __attribute__((aligned(8)));
static u32 g_orig_tbl_len;
static u16 *g_init_0111_ptr;
static u16 g_orig_init_0111;

static u64 g_new_pclk_hw;
static u32 g_new_pclk;
static u32 g_new_llp;
static u32 g_new_fll;
static u32 g_new_mipi;
static u32 g_new_fps10;
static u32 g_new_w;
static u32 g_new_h;
static u32 g_new_trail;

/* Per-adaptor cache snapshots */
#define ADAPTOR_SLOTS 4U
struct adaptor_snap {
	u8 *ctx;
	u8 saved;
	u32 orig_llp, orig_fll, orig_w, orig_h, orig_mipi, orig_fps10, orig_pclk;
	u32 orig_phy_type, orig_lane_num;
};
static struct adaptor_snap g_adaptors[ADAPTOR_SLOTS];
static u8 g_adaptor_lock;

static u64 g_kp_open[32] __attribute__((aligned(16)));
static u64 g_kp_enum_fi[32] __attribute__((aligned(16)));
static u64 g_kp_pad_set[32] __attribute__((aligned(16)));
static u64 g_kp_pad_get[32] __attribute__((aligned(16)));
static u64 g_kp_maxfps[32] __attribute__((aligned(16)));
static u64 g_kp_setfl[32] __attribute__((aligned(16)));
static int g_kp_open_reg, g_kp_enum_fi_reg, g_kp_pad_set_reg, g_kp_pad_get_reg;
static int g_kp_maxfps_reg, g_kp_setfl_reg;
static int g_hits_sync, g_hits_maxfps, g_hits_setfl;

static void lock_adaptors(void)
{
	while (__atomic_test_and_set(&g_adaptor_lock, __ATOMIC_ACQUIRE))
		__asm__ volatile("yield");
}

static void unlock_adaptors(void)
{
	__atomic_clear(&g_adaptor_lock, __ATOMIC_RELEASE);
}

static struct adaptor_snap *find_or_alloc_snap(u8 *ctx)
{
	for (u32 i = 0; i < ADAPTOR_SLOTS; i++) {
		if (!g_adaptors[i].ctx || g_adaptors[i].ctx == ctx) {
			g_adaptors[i].ctx = ctx;
			return &g_adaptors[i];
		}
	}
	return 0;
}

static void sync_adaptor_cache(u8 *ctx)
{
	u32 mode_cnt = *(const u32 *)(ctx + 0x1b28);
	u32 *am;
	struct adaptor_snap *snap;

	if (mode_cnt < (u32)(EXP_MODE + 1) || mode_cnt > 32U)
		return;
	am = (u32 *)(ctx + 0xfd8 + (u32)EXP_MODE * 0x60U);
	if (am[0] != (u32)EXP_MODE)
		return;

	snap = find_or_alloc_snap(ctx);
	if (!snap)
		return;
	if (!snap->saved) {
		snap->orig_llp   = am[0x04 / 4];
		snap->orig_fll   = am[0x08 / 4];
		snap->orig_w     = am[0x0c / 4];
		snap->orig_h     = am[0x10 / 4];
		snap->orig_mipi  = am[0x14 / 4];
		snap->orig_fps10 = am[0x1c / 4];
		snap->orig_pclk  = am[0x20 / 4];
		snap->orig_phy_type = *(const u32 *)(ctx + 0x1bdc);
		snap->orig_lane_num = *(const u32 *)(ctx + 0x1b4c);
		snap->saved = 1;
		_printk("\x01" "6x90_oc_exp: orig_cache s=%d m=%d llp=%u fll=%u w=%u h=%u mipi=%u fps10=%u pclk=%u\n",
			EXP_SENSOR, EXP_MODE, snap->orig_llp, snap->orig_fll, snap->orig_w, snap->orig_h,
			snap->orig_mipi, snap->orig_fps10, snap->orig_pclk);
	}
	am[0x08 / 4] = g_new_fll;
#if !EXP_KEEP_HAL_FPS
	am[0x1c / 4] = g_new_fps10;
#endif
	if (EXP_LLP)
		am[0x04 / 4] = g_new_llp;
	if (EXP_CROP_W && EXP_CROP_H) {
		am[0x0c / 4] = g_new_w;
		am[0x10 / 4] = g_new_h;
	}
	if (EXP_OP || EXP_OP_DIV)
		am[0x14 / 4] = g_new_mipi;
	if (EXP_IVT || EXP_IVT_DIV)
		am[0x20 / 4] = g_new_pclk;
#if EXP_SENSOR == 1 && EXP_IMX758_CPHY
	*(u32 *)(ctx + 0x1bdc) = 2U; /* MIPI_CPHY */
	*(u32 *)(ctx + 0x1b4c) = 2U; /* 3-trio */
#endif
	__atomic_add_fetch(&g_hits_sync, 1, __ATOMIC_RELAXED);
}

static int adaptor_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	u64 sd = regs->regs[0];
	u8 *ctx;
	(void)kp;

	if (!__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) || sd < 0xffff000000000040ULL)
		return 0;
	ctx = (u8 *)(sd - 0x40);
	if (*(const u64 *)(ctx + 0x8a8) != g_entry)
		return 0;

	lock_adaptors();
	sync_adaptor_cache(ctx);
	unlock_adaptors();
	return 0;
}

static int maxfps_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	const u8 *ctx = (const u8 *)regs->regs[0];
	u32 scen = (u32)regs->regs[1];
	u32 req_fps10 = (u32)regs->regs[2];
	(void)kp;

	if (!__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) ||
	    (u64)ctx < 0xffff000000000000ULL)
		return 0;
	if (*(const u64 *)(ctx + 0x6d0) != (u64)g_mode0 || scen != (u32)EXP_MODE)
		return 0;

	if (EXP_FORCE_FPS && req_fps10 != g_new_fps10) {
		int hits = __atomic_add_fetch(&g_hits_maxfps, 1, __ATOMIC_RELAXED);
		regs->regs[2] = g_new_fps10;
		if (hits <= 5)
			_printk("\x01" "6x90_oc_exp: maxfps s=%d m=%d %u->%u\n",
				EXP_SENSOR, EXP_MODE, req_fps10, g_new_fps10);
	}
	return 0;
}

static int setfl_pre_handler(struct kprobe *kp, struct pt_regs *regs)
{
	u8 *ctx = (u8 *)regs->regs[0];
	u32 req_fl = (u32)regs->regs[1] & 0xffffU;
	(void)kp;

	if (!__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) ||
	    (u64)ctx < 0xffff000000000000ULL)
		return 0;
	if (*(const u64 *)(ctx + 0x6d0) != (u64)g_mode0 ||
	    *(const u32 *)(ctx + 0x258) != (u32)EXP_MODE)
		return 0;

	if (EXP_FORCE_FPS) {
		if (*(u32 *)(ctx + 0x2bc) > g_new_fll)
			*(u32 *)(ctx + 0x2bc) = g_new_fll;
		if (req_fl > g_new_fll) {
			int hits = __atomic_add_fetch(&g_hits_setfl, 1, __ATOMIC_RELAXED);
			regs->regs[1] = g_new_fll;
			if (hits <= 5)
				_printk("\x01" "6x90_oc_exp: setfl s=%d m=%d %u->%u\n",
					EXP_SENSOR, EXP_MODE, req_fl, g_new_fll);
		}
	}
	return 0;
}

/* Dynamic register table lookup/patch helpers */
__attribute__((unused))
static int find_reg_sony(const u16 *tbl, u32 pairs, u16 reg, u16 *out_val)
{
	for (u32 i = 0; i < pairs; i++) {
		if (tbl[i * 2] == reg) {
			if (out_val)
				*out_val = tbl[i * 2 + 1];
			return (int)i;
		}
	}
	return -1;
}

__attribute__((unused))
static int patch_reg_sony(u16 *tbl, u32 pairs, u16 reg, u8 val)
{
	int count = 0;
	for (u32 i = 0; i < pairs; i++) {
		if (tbl[i * 2] == reg) {
			tbl[i * 2 + 1] = val;
			count++;
		}
	}
	return count > 0 ? 0 : -22;
}

/* Samsung S5KGD2 direct registers follow page switch 0x6028 / 0x4000 */
__attribute__((unused))
static int find_reg_s5k(const u16 *tbl, u32 pairs, u16 reg, u16 *out_val)
{
	u32 start = 0;
	for (u32 i = 0; i < pairs; i++) {
		if (tbl[i * 2] == 0x6028 && tbl[i * 2 + 1] == 0x4000)
			start = i + 1;
	}
	for (u32 i = start; i < pairs; i++) {
		if (tbl[i * 2] == reg) {
			if (out_val)
				*out_val = tbl[i * 2 + 1];
			return (int)i;
		}
	}
	return -1;
}

__attribute__((unused))
static int patch_reg_s5k(u16 *tbl, u32 pairs, u16 reg, u16 val)
{
	int idx = find_reg_s5k(tbl, pairs, reg, 0);
	if (idx < 0)
		return -22;
	tbl[(u32)idx * 2 + 1] = val;
	return 0;
}

__attribute__((unused))
static u32 compute_dphy_trail(u32 mipi_px_rate, u32 orig_trail)
{
	/* ISP7s seninf: M = floor(mipi_px_rate * 10 / 4 / 1e6) Mbps/lane;
	 * T = floor(224000 / M) - dphy_trail (ns). Keep T >= 18 ns. */
	u64 M = ((u64)mipi_px_rate * 10ULL) / 4000000ULL;
	u32 budget;
	if (M == 0)
		return orig_trail;
	budget = (u32)(224000ULL / M);
	if (budget <= 20U)
		return 10U;
	if (orig_trail <= budget - 18U)
		return orig_trail;
	return budget - 18U;
}

static int prepare_experiment(void)
{
	u64 anchor = 0;
	u8 *m0 = 0;
	u16 *orig_tbl;
	u32 tbl_words, pairs;
	u32 orig_pclk, orig_llp, orig_mipi, orig_trail;
	u32 eff_w, eff_h, align_step, exp_margin, min_fl;
	u32 cit;
	int err = 0;

#if EXP_SENSOR == 0
	g_entry = call_klookup(g_klookup, "imx989pd2242_mipi_raw_entry");
	anchor  = call_klookup(g_klookup, "imx989pd2242_preview_setting");
	g_mode_cnt = 21;
	align_step = 4;
	exp_margin = 48;
	if (anchor) m0 = (u8 *)(anchor - 0x11e8);
#elif EXP_SENSOR == 1
	g_entry = call_klookup(g_klookup, "imx758pd2242_mipi_raw_entry");
	anchor  = call_klookup(g_klookup, "imx758pd2242_preview_setting");
	g_mode_cnt = 14;
	align_step = 1;
	exp_margin = 64;
	if (anchor) m0 = (u8 *)(anchor - 0xc00);
#elif EXP_SENSOR == 2
	g_entry = call_klookup(g_klookup, "imx663pd2242_mipi_raw_entry");
	anchor  = call_klookup(g_klookup, "imx663pd2242_preview_setting");
	g_mode_cnt = 20;
	align_step = 2;
	exp_margin = 16;
	if (anchor) m0 = (u8 *)(anchor - 0x10f0);
#elif EXP_SENSOR == 3
	g_entry = call_klookup(g_klookup, "s5kgd2pd2242_mipi_raw_entry");
	anchor  = call_klookup(g_klookup, "s5kgd2pd2242_sensortableinfo");
	g_mode_cnt = 11;
	align_step = 2;
	exp_margin = 16;
	if (anchor) m0 = (u8 *)(anchor + 0x188c);
#endif

	if (!g_entry || !m0 || (u32)EXP_MODE >= g_mode_cnt) {
		_printk("\x01" "3x90_oc_exp: symbol lookup failed s=%d m=%d entry=%llx m0=%px\n",
			EXP_SENSOR, EXP_MODE, g_entry, m0);
		return -2;
	}
#if EXP_SENSOR < 3
	if (*(u64 *)(m0 + 0x00) != anchor) {
		_printk("\x01" "3x90_oc_exp: m0 anchor verify failed s=%d got=%llx exp=%llx\n",
			EXP_SENSOR, *(u64 *)(m0 + 0x00), anchor);
		return -22;
	}
#else
	if (*(u32 *)(m0 + 0x24) != 1592000000U || *(u16 *)(m0 + 0x68) != 3264U) {
		_printk("\x01" "3x90_oc_exp: s5kgd2 m0 verify failed pclk=%u w=%u\n",
			*(u32 *)(m0 + 0x24), *(u16 *)(m0 + 0x68));
		return -22;
	}
#endif

	g_mode0 = m0;
	g_mode_ptr = m0 + (u32)EXP_MODE * 0xd8U;
	my_memcpy(g_orig_mode, g_mode_ptr, 0xd8);

	orig_tbl   = *(u16 **)(g_mode_ptr + 0x00);
	tbl_words  = *(u32 *)(g_mode_ptr + 0x08);
	orig_pclk  = *(u32 *)(g_mode_ptr + 0x24);
	orig_llp   = *(u32 *)(g_mode_ptr + 0x28);
	orig_mipi  = *(u32 *)(g_mode_ptr + 0x34);
	orig_trail = *(u32 *)(g_mode_ptr + 0x90);
	eff_w      = *(u16 *)(g_mode_ptr + 0x68);
	eff_h      = *(u16 *)(g_mode_ptr + 0x6a);

	if (!orig_tbl || tbl_words == 0 || (tbl_words & 1U) || tbl_words > 512U ||
	    orig_pclk == 0 || orig_llp == 0 || eff_w == 0 || eff_h == 0) {
		_printk("\x01" "3x90_oc_exp: mode sanity failed s=%d m=%d words=%u pclk=%u llp=%u %ux%u\n",
			EXP_SENSOR, EXP_MODE, tbl_words, orig_pclk, orig_llp, eff_w, eff_h);
		return -22;
	}

	g_orig_tbl_len = tbl_words;
	pairs = tbl_words / 2U;
	my_memcpy(g_patched_tbl, orig_tbl, tbl_words * sizeof(u16));

#if EXP_SENSOR == 0 && EXP_MODE == 20 && EXP_ALLOW_DCG_M20
	{
		u16 r0112 = 0, r0113 = 0;
		u8 *fd_chk = *(u8 **)(g_mode_ptr + 0xb0);
		find_reg_sony(g_patched_tbl, pairs, 0x0112, &r0112);
		find_reg_sony(g_patched_tbl, pairs, 0x0113, &r0113);
		if (tbl_words != 368U || r0112 != 0x0eU || r0113 != 0x0eU ||
		    !fd_chk || fd_chk[1] != 0x2dU || eff_w != 4096U || eff_h != 3072U) {
			_printk("\x01" "3x90_oc_exp: DCG m20 verify failed (words=%u 0112=%x 0113=%x dt=%x %ux%u)\n",
				tbl_words, r0112, r0113, fd_chk ? fd_chk[1] : 0, eff_w, eff_h);
			return -22;
		}
		if (align_step < 4U)
			align_step = 4U;
	}
#endif

	g_new_pclk_hw = (u64)orig_pclk;
	g_new_pclk  = orig_pclk;
	g_new_llp   = EXP_LLP ? (u32)EXP_LLP : orig_llp;
	g_new_mipi  = orig_mipi;
	g_new_trail = orig_trail;
	g_new_w     = EXP_CROP_W ? (u32)EXP_CROP_W : eff_w;
	g_new_h     = EXP_CROP_H ? (u32)EXP_CROP_H : eff_h;
	g_new_fps10 = (u32)EXP_FPS * 10U;

#if EXP_SENSOR < 3
	/* Sony sensor PLL / LLP / Crop / VTS patching */
	if (EXP_IVT || EXP_IVT_DIV || EXP_IVT_PREDIV) {
		u16 r0301 = 5, r0303 = 2, r0305 = 4, o6 = 0, o7 = 0;
		u32 ivt_val;
		find_reg_sony(g_patched_tbl, pairs, 0x0301, &r0301);
		find_reg_sony(g_patched_tbl, pairs, 0x0303, &r0303);
		find_reg_sony(g_patched_tbl, pairs, 0x0305, &r0305);
		find_reg_sony(orig_tbl, pairs, 0x0306, &o6);
		find_reg_sony(orig_tbl, pairs, 0x0307, &o7);
		ivt_val = EXP_IVT ? (u32)EXP_IVT : (((u32)(o6 & 0xff) << 8) | (o7 & 0xff));
		if (EXP_IVT_DIV) {
			r0303 = (u16)EXP_IVT_DIV;
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x0303, (u8)(r0303 & 0xff));
		}
		if (EXP_IVT_PREDIV) {
			r0305 = (u16)EXP_IVT_PREDIV;
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x0305, (u8)(r0305 & 0xff));
		}
		if (EXP_IVT) {
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x0306, (u8)((ivt_val >> 8) & 0xff));
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x0307, (u8)(ivt_val & 0xff));
		}
#if EXP_SENSOR == 0
		if (r0301 && r0303 && r0305)
			g_new_pclk_hw = (26000000ULL * 32ULL * (u64)ivt_val) /
					((u64)r0301 * r0303 * r0305);
		g_new_pclk = (g_new_pclk_hw > 4290000000ULL) ? 4290000000U : (u32)g_new_pclk_hw;
#else
		if (r0301 && r0303 && r0305)
			g_new_pclk_hw = (26000000ULL * 4ULL * (u64)ivt_val) /
					((u64)r0301 * r0303 * r0305);
		g_new_pclk = (u32)g_new_pclk_hw;
#endif
	}

	if (EXP_OP || EXP_OP_DIV) {
		u16 r030b = 2, r030d = 3, r030e = 0, r030f = 0;
		u32 op_mult, op_div;
		find_reg_sony(g_patched_tbl, pairs, 0x030b, &r030b);
		find_reg_sony(g_patched_tbl, pairs, 0x030d, &r030d);
		find_reg_sony(g_patched_tbl, pairs, 0x030e, &r030e);
		find_reg_sony(g_patched_tbl, pairs, 0x030f, &r030f);
		op_mult = EXP_OP ? (u32)EXP_OP : (((u32)(r030e & 0xff) << 8) | (r030f & 0xff));
		op_div  = EXP_OP_DIV ? (u32)EXP_OP_DIV : (u32)(r030b & 0xff);
		if (EXP_OP) {
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x030e, (u8)((op_mult >> 8) & 0xff));
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x030f, (u8)(op_mult & 0xff));
		}
		if (EXP_OP_DIV)
			err |= patch_reg_sony(g_patched_tbl, pairs, 0x030b, (u8)(op_div & 0xff));
#if EXP_SENSOR == 0
		if (op_div && r030d) {
			g_new_mipi = (u32)((26000000ULL * 48ULL * (u64)op_mult) /
					   (70ULL * (u64)op_div * r030d));
			if (!(EXP_MODE == 20 && op_mult == 329U && op_div == 1U && r030d == 3U)) {
				u32 eff_op = (u32)(((u64)op_mult * 3ULL) / ((u64)op_div * r030d));
				u32 t4f = (eff_op * 32U + 182U) / 365U;
				u32 t51 = (eff_op * 25U + 182U) / 365U;
				u32 t53 = (eff_op * 47U + 182U) / 365U;
				if (t4f > 0x7fU) t4f = 0x7fU;
				if (t51 > 0x7fU) t51 = 0x7fU;
				if (t53 > 0x7fU) t53 = 0x7fU;
				err |= patch_reg_sony(g_patched_tbl, pairs, 0x084f, (u8)t4f);
				err |= patch_reg_sony(g_patched_tbl, pairs, 0x0851, (u8)t51);
				err |= patch_reg_sony(g_patched_tbl, pairs, 0x0853, (u8)t53);
			}
		}
#else
		if (op_div && r030d)
			g_new_mipi = (u32)((26000000ULL * 4ULL * (u64)op_mult) / (10ULL * op_div * r030d));
		g_new_trail = compute_dphy_trail(g_new_mipi, orig_trail);
#endif
	}

#if EXP_SENSOR == 1 && EXP_IMX758_FAST_DPHY
	/* Match Sony IMX758 custom1 (2496 Mbps/lane) final suffix D-PHY TX timings */
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x080b, 0xff);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x080d, 0x9f);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x080e, 0x01);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x080f, 0x2f);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0811, 0x9f);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0813, 0x9f);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0815, 0x9f);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0817, 0xaf);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0819, 0x8f);
	patch_reg_sony(g_patched_tbl, pairs, 0x0824, 0x01);
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0825, 0x0f);
#endif
#if EXP_SENSOR == 1 && EXP_IMX758_M12_READOUT
	patch_reg_sony(g_patched_tbl, pairs, 0x3093, 0x01);
	patch_reg_sony(g_patched_tbl, pairs, 0x3479, 0x00);
#endif
#if EXP_SENSOR == 1 && EXP_IMX758_CPHY
	{
		u64 init_addr = call_klookup(g_klookup, "imx758pd2242_init_setting");
		if (init_addr) {
			u16 *it = (u16 *)init_addr;
			for (u32 i = 0; i < 64; i++) {
				if (it[i * 2] == 0x0111) {
					g_init_0111_ptr = &it[i * 2 + 1];
					g_orig_init_0111 = *g_init_0111_ptr;
					break;
				}
			}
		}
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0114, 0x02); /* 3-trio C-PHY */
		g_new_trail = 0U;
	}
#endif

	if (EXP_LLP) {
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0342, (u8)((g_new_llp >> 8) & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0343, (u8)(g_new_llp & 0xff));
	}

#if EXP_CROP_W > 0 && EXP_CROP_H > 0
	{
		u32 x0 = ((8192U - g_new_w) / 2U) & ~3U;
		u32 y0 = ((6144U - g_new_h) / 2U) & ~3U;
		u32 x1 = x0 + g_new_w - 1U;
		u32 y1 = y0 + g_new_h - 1U;
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0344, (u8)(x0 >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0345, (u8)(x0 & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0346, (u8)(y0 >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0347, (u8)(y0 & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0348, (u8)(x1 >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0349, (u8)(x1 & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034a, (u8)(y1 >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034b, (u8)(y1 & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0408, 0);
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x0409, 0);
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040a, 0);
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040b, 0);
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040c, (u8)(g_new_w >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040d, (u8)(g_new_w & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040e, (u8)(g_new_h >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x040f, (u8)(g_new_h & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034c, (u8)(g_new_w >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034d, (u8)(g_new_w & 0xff));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034e, (u8)(g_new_h >> 8));
		err |= patch_reg_sony(g_patched_tbl, pairs, 0x034f, (u8)(g_new_h & 0xff));
	}
#endif

	min_fl = g_new_h + exp_margin;
#if EXP_SENSOR == 1 && (EXP_MODE == 9 || EXP_MODE == 12 || EXP_MODE == 13)
	if (min_fl < g_new_h + 136U)
		min_fl = g_new_h + 136U;
#endif
	g_new_fll = EXP_FLL ? (u32)EXP_FLL : (u32)(g_new_pclk_hw / ((u64)g_new_llp * (u64)EXP_FPS));
	if (align_step > 1U)
		g_new_fll = (g_new_fll + align_step - 1U) & ~(align_step - 1U);
	if (g_new_fll < min_fl)
		g_new_fll = (min_fl + align_step - 1U) & ~(align_step - 1U);
	if (g_new_fll > 65532U)
		g_new_fll = 65532U;

	cit = (g_new_fll > exp_margin + 16U) ? (g_new_fll - exp_margin) : 16U;
	if (align_step > 1U)
		cit &= ~(align_step - 1U);

	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0340, (u8)((g_new_fll >> 8) & 0xff));
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0341, (u8)(g_new_fll & 0xff));
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0202, (u8)((cit >> 8) & 0xff));
	err |= patch_reg_sony(g_patched_tbl, pairs, 0x0203, (u8)(cit & 0xff));

#else
	/* Samsung S5KGD2 (16-bit register values after 0x6028/0x4000) */
	if (EXP_IVT) {
		u16 orig_ivt = 0;
		if (find_reg_s5k(orig_tbl, pairs, 0x0306, &orig_ivt) < 0 || !orig_ivt)
			return -22;
		err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0306, (u16)EXP_IVT);
		g_new_pclk = (u32)(((u64)orig_pclk * (u64)EXP_IVT) / orig_ivt);
		g_new_pclk_hw = (u64)g_new_pclk;
	}
	if (EXP_OP || EXP_OP_DIV) {
		u16 orig_op = 0, orig_div = 1;
		u32 new_op, new_div;
		find_reg_s5k(orig_tbl, pairs, 0x0310, &orig_op);
		find_reg_s5k(orig_tbl, pairs, 0x0312, &orig_div);
		new_op  = EXP_OP ? (u32)EXP_OP : orig_op;
		new_div = EXP_OP_DIV ? (u32)EXP_OP_DIV : orig_div;
		if (EXP_OP)
			err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0310, (u16)new_op);
		if (EXP_OP_DIV)
			err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0312, (u16)new_div);
		if (orig_op && new_div)
			g_new_mipi = (u32)(((u64)orig_mipi * new_op * orig_div) / ((u64)orig_op * new_div));
		g_new_trail = compute_dphy_trail(g_new_mipi, orig_trail);
	}
	if (EXP_LLP)
		err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0342, (u16)g_new_llp);

	min_fl = g_new_h + exp_margin;
#if EXP_SENSOR == 1 && (EXP_MODE == 9 || EXP_MODE == 12 || EXP_MODE == 13)
	if (min_fl < g_new_h + 136U)
		min_fl = g_new_h + 136U;
#endif
	g_new_fll = (u32)(g_new_pclk_hw / ((u64)g_new_llp * (u64)EXP_FPS));
	g_new_fll = (g_new_fll + 1U) & ~1U;
	if (g_new_fll < min_fl)
		g_new_fll = (min_fl + 1U) & ~1U;
	if (g_new_fll > 65532U)
		g_new_fll = 65532U;

	cit = 0x0100U;
	if (cit + exp_margin >= g_new_fll)
		cit = g_new_fll - exp_margin;
	err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0340, (u16)g_new_fll);
	err |= patch_reg_s5k(g_patched_tbl, pairs, 0x0202, (u16)cit);
#endif

	if (err) {
		_printk("\x01" "3x90_oc_exp: register patch failed s=%d m=%d\n", EXP_SENSOR, EXP_MODE);
		return -22;
	}

	/* Save frame_desc[0] if cropping */
	g_fd_ptr = *(u16 **)(g_mode_ptr + 0xb0);
	if (EXP_CROP_W > 0 && EXP_CROP_H > 0 && g_fd_ptr) {
		g_orig_fd_w = *(u16 *)((u8 *)g_fd_ptr + 4);
		g_orig_fd_h = *(u16 *)((u8 *)g_fd_ptr + 6);
	}

	return 0;
}

static void publish_experiment(void)
{
	u8 *m = g_mode_ptr;

	*(volatile u64 *)(m + 0x00) = (u64)g_patched_tbl;
	*(u32 *)(m + 0x24) = g_new_pclk;
	*(u32 *)(m + 0x28) = g_new_llp;
	*(u32 *)(m + 0x2c) = g_new_fll;
#if !EXP_KEEP_HAL_FPS
	*(u16 *)(m + 0x30) = (u16)g_new_fps10;
#endif
	*(u32 *)(m + 0x34) = g_new_mipi;
	*(u32 *)(m + 0x90) = g_new_trail;
#if EXP_SENSOR == 1 && EXP_IMX758_CPHY
	if (g_init_0111_ptr)
		*g_init_0111_ptr = 0x0003U; /* CSI_SIG_MODE = C-PHY */
#endif

#if EXP_CROP_W > 0 && EXP_CROP_H > 0
	{
		u16 *ws = (u16 *)(m + 0x4c);
		u16 x0 = (u16)(((8192U - g_new_w) / 2U) & ~3U);
		u16 y0 = (u16)(((6144U - g_new_h) / 2U) & ~3U);
		ws[0] = 8192; ws[1] = 6144;
		ws[2] = x0;   ws[3] = y0;
		ws[4] = (u16)g_new_w; ws[5] = (u16)g_new_h;
		ws[6] = (u16)g_new_w; ws[7] = (u16)g_new_h;
		ws[8] = 0;    ws[9] = 0;
		ws[10] = (u16)g_new_w; ws[11] = (u16)g_new_h;
		ws[12] = 0;   ws[13] = 0;
		ws[14] = (u16)g_new_w; ws[15] = (u16)g_new_h;
		if (g_fd_ptr) {
			*(u16 *)((u8 *)g_fd_ptr + 4) = (u16)g_new_w;
			*(u16 *)((u8 *)g_fd_ptr + 6) = (u16)g_new_h;
			g_fd_modified = 1;
		}
	}
#endif

	__asm__ volatile("dmb ish" ::: "memory");
	wait_rcu();
	__atomic_store_n(&g_active, 1, __ATOMIC_RELEASE);
}

static void restore_ctx_word(u32 *field, u32 patched, u32 original)
{
	u32 cur;
	if (original != patched &&
	    !copy_ctx(g_read_nofault, &cur, field, sizeof(cur)) && cur == patched)
		__atomic_compare_exchange_n(field, &cur, original, 0,
					    __ATOMIC_ACQ_REL, __ATOMIC_RELAXED);
}

static void restore_adaptors(void)
{
	for (u32 i = 0; i < ADAPTOR_SLOTS; i++) {
		struct adaptor_snap *snap = &g_adaptors[i];
		u8 *ctx = snap->ctx;
		u64 entry;
		u32 *am, scene;

		if (!snap->saved || (u64)ctx < 0xffff000000000000ULL ||
		    copy_ctx(g_read_nofault, &entry, ctx + 0x8a8, sizeof(entry)) ||
		    entry != g_entry)
			continue;
		am = (u32 *)(ctx + 0xfd8 + (u32)EXP_MODE * 0x60U);
		if (copy_ctx(g_read_nofault, &scene, am, sizeof(scene)) || scene != (u32)EXP_MODE)
			continue;
		restore_ctx_word(am + 0x04 / 4, g_new_llp,   snap->orig_llp);
		restore_ctx_word(am + 0x08 / 4, g_new_fll,   snap->orig_fll);
		restore_ctx_word(am + 0x0c / 4, g_new_w,     snap->orig_w);
		restore_ctx_word(am + 0x10 / 4, g_new_h,     snap->orig_h);
		restore_ctx_word(am + 0x14 / 4, g_new_mipi,  snap->orig_mipi);
		restore_ctx_word(am + 0x1c / 4, g_new_fps10, snap->orig_fps10);
		restore_ctx_word(am + 0x20 / 4, g_new_pclk,  snap->orig_pclk);
#if EXP_SENSOR == 1 && EXP_IMX758_CPHY
		restore_ctx_word((u32 *)(ctx + 0x1bdc), 2U, snap->orig_phy_type);
		restore_ctx_word((u32 *)(ctx + 0x1b4c), 2U, snap->orig_lane_num);
#endif
	}
}

__attribute__((no_sanitize("cfi"), noinline))
static int reg_kp(void *kp_buf, const char *sym, int (*handler)(struct kprobe *, struct pt_regs *), int *flag)
{
	u8 *kp = (u8 *)kp_buf;
	u64 addr = call_klookup(g_klookup, sym);
	int ret;

	if (!addr) {
		_printk("\x01" "4x90_oc_exp: symbol %s not found\n", sym);
		return -2;
	}
	my_memset(kp, 0, 256);
	*(u64 *)(kp + 0x28) = addr;
	*(int (**)(struct kprobe *, struct pt_regs *))(kp + 0x40) = handler;
	ret = register_kprobe((struct kprobe *)kp);
	if (ret == 0)
		*flag = 1;
	else
		_printk("\x01" "3x90_oc_exp: kprobe %s failed %d\n", sym, ret);
	return ret;
}

static void unregister_all(void)
{
	if (g_kp_setfl_reg)  { unregister_kprobe((struct kprobe *)g_kp_setfl);  g_kp_setfl_reg = 0; }
	if (g_kp_maxfps_reg) { unregister_kprobe((struct kprobe *)g_kp_maxfps); g_kp_maxfps_reg = 0; }
	if (g_kp_pad_get_reg){ unregister_kprobe((struct kprobe *)g_kp_pad_get);g_kp_pad_get_reg = 0; }
	if (g_kp_pad_set_reg){ unregister_kprobe((struct kprobe *)g_kp_pad_set);g_kp_pad_set_reg = 0; }
	if (g_kp_enum_fi_reg){ unregister_kprobe((struct kprobe *)g_kp_enum_fi);g_kp_enum_fi_reg = 0; }
	if (g_kp_open_reg)   { unregister_kprobe((struct kprobe *)g_kp_open);   g_kp_open_reg = 0; }
}

__attribute__((no_sanitize("cfi"), visibility("default")))
int init_module(void)
{
	int ret;

	g_klookup = resolve_klookup();
	if (!g_klookup)
		return -22;
	g_sync_rcu = (void (*)(void))call_klookup(g_klookup, "synchronize_rcu");
	g_read_nofault = (long (*)(void *, const void *, u64))call_klookup(g_klookup, "copy_from_kernel_nofault");
	if (!g_sync_rcu || !g_read_nofault)
		return -2;

	ret = prepare_experiment();
	if (ret < 0)
		return ret;

	ret = reg_kp(g_kp_open, "imgsensor_open", adaptor_pre_handler, &g_kp_open_reg);
	if (ret < 0) goto fail;
	ret = reg_kp(g_kp_enum_fi, "imgsensor_enum_frame_interval", adaptor_pre_handler, &g_kp_enum_fi_reg);
	if (ret < 0) goto fail;
	ret = reg_kp(g_kp_pad_set, "imgsensor_set_pad_format", adaptor_pre_handler, &g_kp_pad_set_reg);
	if (ret < 0) goto fail;
	ret = reg_kp(g_kp_pad_get, "imgsensor_get_pad_format", adaptor_pre_handler, &g_kp_pad_get_reg);
	if (ret < 0) goto fail;
	ret = reg_kp(g_kp_maxfps, "imgsensor:set_max_framerate_by_scenario", maxfps_pre_handler, &g_kp_maxfps_reg);
	if (ret < 0) goto fail;
	ret = reg_kp(g_kp_setfl, "imgsensor:set_frame_length", setfl_pre_handler, &g_kp_setfl_reg);
	if (ret < 0) goto fail;

	publish_experiment();
	_printk("\x01" "6x90_oc_exp: ACTIVE s=%d m=%d %ux%u target=%dfps pclk=%u llp=%u fll=%u mipi=%u trail=%u (ivt=%d op=%d opdiv=%d)\n",
		EXP_SENSOR, EXP_MODE, g_new_w, g_new_h, EXP_FPS, g_new_pclk, g_new_llp, g_new_fll,
		g_new_mipi, g_new_trail, EXP_IVT, EXP_OP, EXP_OP_DIV);
	return 0;

fail:
	unregister_all();
	return ret;
}

__attribute__((no_sanitize("cfi"), visibility("default")))
void cleanup_module(void)
{
	__atomic_store_n(&g_active, 0, __ATOMIC_RELEASE);
	unregister_all();
	wait_rcu();
	if (g_init_0111_ptr)
		*g_init_0111_ptr = g_orig_init_0111;
	if (g_mode_ptr) {
#if EXP_SENSOR == 0 && EXP_MODE == 20 && EXP_ALLOW_DCG_M20
		if (*(u64 *)(g_mode_ptr + 0x00) == (u64)g_patched_tbl) {
			*(volatile u64 *)(g_mode_ptr + 0x00) = *(u64 *)(g_orig_mode + 0x00);
			*(u32 *)(g_mode_ptr + 0x24) = *(u32 *)(g_orig_mode + 0x24);
			*(u32 *)(g_mode_ptr + 0x28) = *(u32 *)(g_orig_mode + 0x28);
			*(u32 *)(g_mode_ptr + 0x2c) = *(u32 *)(g_orig_mode + 0x2c);
			*(u16 *)(g_mode_ptr + 0x30) = *(u16 *)(g_orig_mode + 0x30);
			*(u32 *)(g_mode_ptr + 0x34) = *(u32 *)(g_orig_mode + 0x34);
			*(u32 *)(g_mode_ptr + 0x90) = *(u32 *)(g_orig_mode + 0x90);
		}
#else
		my_memcpy(g_mode_ptr, g_orig_mode, 0xd8);
#endif
		if (g_fd_modified && g_fd_ptr) {
			*(u16 *)((u8 *)g_fd_ptr + 4) = g_orig_fd_w;
			*(u16 *)((u8 *)g_fd_ptr + 6) = g_orig_fd_h;
		}
		__asm__ volatile("dmb ish" ::: "memory");
		wait_rcu();
	}
	restore_adaptors();
	_printk("\x01" "6x90_oc_exp: RESTORED s=%d m=%d (sync=%d maxfps=%d setfl=%d)\n",
		EXP_SENSOR, EXP_MODE,
		__atomic_load_n(&g_hits_sync, __ATOMIC_RELAXED),
		__atomic_load_n(&g_hits_maxfps, __ATOMIC_RELAXED),
		__atomic_load_n(&g_hits_setfl, __ATOMIC_RELAXED));
}

void *__keep_for_cfi[6] = {
	(void *)init_module,
	(void *)cleanup_module,
	(void *)adaptor_pre_handler,
	(void *)maxfps_pre_handler,
	(void *)setfl_pre_handler,
	(void *)call_klookup,
};
