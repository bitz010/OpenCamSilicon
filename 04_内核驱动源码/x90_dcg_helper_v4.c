// SPDX-License-Identifier: GPL-2.0
/*
 * Reversible PD2242 sensor timing and DCG16 helper for the stock imgsensor ABI.
 * FPS requests continue through the vendor driver's frame-length controls.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;

struct kprobe;
struct device;
struct device_driver;
struct mutex;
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
static void (*g_msleep)(unsigned int);
static void (*g_mutex_lock)(struct mutex *);
static void (*g_mutex_unlock)(struct mutex *);
static int (*g_driver_for_each_device)(struct device_driver *, struct device *,
				      void *, int (*)(struct device *, void *));
static struct device_driver *g_imgsensor_driver;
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

#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MODE_STRIDE 0xd8U
#define ADAPTOR_MODES 0xfd8U
#define ADAPTOR_MODE_STRIDE 0x60U
#define ADAPTOR_MODE_COUNT 0x1b28U
#define ADAPTOR_SUBDRV 0x8a8U
#define ADAPTOR_SD 0x40U
#define ADAPTOR_MBUS 0x1c64U
#define ADAPTOR_SLOTS 8U
#define I2C_DRIVER_DEVICE_DRIVER 0x38U
#define DEVICE_DRIVER 0x88U
#define DEVICE_DRIVER_DATA 0x98U
#define DEVICE_MUTEX 0xa0U
#define ADAPTOR_DEVICE 0x38U
#define I2C_DRIVER_DEVICE_DRIVER 0x38U
#define DEVICE_DRIVER 0x88U
#define DEVICE_DRIVER_DATA 0x98U
#define DEVICE_MUTEX 0xa0U
#define ADAPTOR_DEVICE 0x38U
#define MAX_PATCHES_PER_SENSOR 7U
#define TABLE_WORDS 400U

enum sensor_id { IMX989, IMX758, IMX663, S5KGD2 };

enum mode_field {
	MODE_WORDS = 0x08, MODE_SEAMLESS_GROUP = 0x0c,
	MODE_SEAMLESS_TABLE = 0x10, MODE_SEAMLESS_LEN = 0x18,
	MODE_HDR = 0x20, MODE_PCLK = 0x24, MODE_LLP = 0x28,
	MODE_FLL = 0x2c, MODE_FPS = 0x30, MODE_MIPI = 0x34,
	MODE_WINSIZE = 0x4c, MODE_WIDTH = 0x68, MODE_HEIGHT = 0x6a,
	MODE_FINE_INTEG_LINE = 0x84, MODE_CSI = 0x90,
	MODE_FD = 0xb0, MODE_FD_COUNT = 0xb8,
};

struct mode_config {
	u8 scene;
	u8 source;
	u16 words;
	u32 delta;
	u16 fps10;
	u16 ivt;
	u16 op;
	u16 fll;
	u8 ivt_div;
	u8 op_div;
};

static const struct mode_config imx989_modes[] = {
	/* scene, source, stock words, table delta, fps10, IVT, OP, FLL, dividers */
	{  7,  7, 338, 0x147c, 1200,   0,   0, 2864, 0, 0 },
	{  9,  9, 338, 0x19ec,  300,   0, 460,    0, 2, 0 },
	{ 11, 11, 346, 0x1f52,  500, 315, 329,    0, 0, 1 },
	{ 12, 12, 346, 0x221a,  600, 330, 460,    0, 0, 0 },
	{ 17, 17, 338, 0x311e,  440, 330, 460,    0, 0, 0 },
	{ 18,  0, 346, 0x33d6,  900, 330, 425, 3496, 0, 0 },
	{ 20, 20, 346, 0x397a,  500, 511,   0, 3136, 0, 0 },
};

static const struct mode_config imx758_modes[] = {
	{  5,  5, 234, 0x50c, 480,   0,   0,    0, 0, 0 },
	{  9,  9, 186, 0x6f4, 190, 407, 320,    0, 0, 1 },
	{ 12, 12, 186, 0x872, 450, 490, 288,    0, 0, 1 },
	{ 13,  9, 186, 0xa6a, 240, 370, 288, 4550, 0, 1 },
};

static const struct mode_config imx663_modes[] = {
	{  5,  5, 150, 0x622,  480, 340, 0, 0, 0, 0 },
	{  6,  6, 150, 0x762, 1200,   0, 0, 0, 0, 0 },
};

static const struct mode_config s5kgd2_modes[] = {
	{ 10, 10, 400, 0x41a8, 900, 0, 0, 0, 0, 0 },
};

struct sensor_config {
	const char *entry_symbol;
	const char *anchor_symbol;
	int mode0_delta;
	u32 preview_delta;
	u16 preview_words;
	u8 mode_count;
	u8 patch_count;
	const struct mode_config *modes;
};

static const struct sensor_config configs[] = {
	[IMX989] = { "imx989pd2242_mipi_raw_entry", "imx989pd2242_preview_setting",
		     -0x11e8, 0, 350, 21, ARRAY_SIZE(imx989_modes), imx989_modes },
	[IMX758] = { "imx758pd2242_mipi_raw_entry", "imx758pd2242_preview_setting",
		     -0xc00, 0, 186, 14, ARRAY_SIZE(imx758_modes), imx758_modes },
	[IMX663] = { "imx663pd2242_mipi_raw_entry", "imx663pd2242_preview_setting",
		     -0x10f0, 0, 150, 20, ARRAY_SIZE(imx663_modes), imx663_modes },
	[S5KGD2] = { "s5kgd2pd2242_mipi_raw_entry", "s5kgd2pd2242_sensortableinfo",
		     0x188c, 0x2204, 400, 11, ARRAY_SIZE(s5kgd2_modes), s5kgd2_modes },
};

_Static_assert(ARRAY_SIZE(imx989_modes) + ARRAY_SIZE(imx758_modes) +
	       ARRAY_SIZE(imx663_modes) + ARRAY_SIZE(s5kgd2_modes) == 14, "mode count");
_Static_assert(ARRAY_SIZE(imx989_modes) == MAX_PATCHES_PER_SENSOR, "snapshot capacity");

/* imgsensor.ko BTF: sensor_mode, with the complete mtk_csi_param byte span. */
struct sensor_mode_cache {
	u32 id, llp, fll, width, height, mipi_pixel_rate;
	u32 cust_pixel_rate, max_framerate, pclk;
	u64 linetime_in_ns, linetime_in_ns_readout, fine_intg_line;
	u32 csi_param[7];
	u8 esd_reset_by_user;
};

_Static_assert(sizeof(struct sensor_mode_cache) == ADAPTOR_MODE_STRIDE, "sensor_mode size");
_Static_assert(__builtin_offsetof(struct sensor_mode_cache, linetime_in_ns) == 0x28 &&
	       __builtin_offsetof(struct sensor_mode_cache, linetime_in_ns_readout) == 0x30 &&
	       __builtin_offsetof(struct sensor_mode_cache, fine_intg_line) == 0x38 &&
	       __builtin_offsetof(struct sensor_mode_cache, csi_param) == 0x40, "sensor_mode ABI");

struct cache_snap {
	struct sensor_mode_cache original;
	u8 saved;
};

struct adaptor_snap {
	u8 *ctx;
	enum sensor_id sensor;
	struct cache_snap modes[MAX_PATCHES_PER_SENSOR];
	u32 orig_mbus;
	u32 applied_mbus;
	u8 mbus_saved;
};

struct mode_patch {
	u8 *live;
	u8 original[MODE_STRIDE] __attribute__((aligned(8)));
	u8 patched[MODE_STRIDE] __attribute__((aligned(8)));
	u16 table[TABLE_WORDS] __attribute__((aligned(8)));
};

struct sensor_state {
	u64 entry;
	u8 *mode0;
	struct mode_patch modes[MAX_PATCHES_PER_SENSOR];
	struct adaptor_snap adaptors[ADAPTOR_SLOTS];
};

static struct sensor_state g_sensors[ARRAY_SIZE(configs)];
static u8 g_adaptor_lock;
static u8 *g_mode0;
static u8 *g_fd_c16;
static u8 g_orig_fd_c16[4];
static const u8 fd_offsets[] = { 1, 11, 12, 13 };
static const u8 dcg_fd_values[] = { 0x2d, 0x32, 10, 0x03 };

static u8 *g_m13_fd_live;
static u16 g_m13_orig_w, g_m13_orig_h;
static u8 g_m13_fd[10] __attribute__((aligned(8)));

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

static int adaptor_sensor(const u8 *ctx)
{
	u64 entry = *(const u64 *)(ctx + ADAPTOR_SUBDRV);

	for (u32 i = 0; i < ARRAY_SIZE(configs); i++)
		if (entry == g_sensors[i].entry)
			return (int)i;
	return -1;
}

static struct adaptor_snap *find_adaptor_snapshot(enum sensor_id sensor, const u8 *ctx)
{
	struct adaptor_snap *slots = g_sensors[sensor].adaptors;

	for (u32 i = 0; i < ADAPTOR_SLOTS; i++)
		if (slots[i].ctx == ctx && slots[i].sensor == sensor)
			return &slots[i];
	return 0;
}

/* Caller holds g_adaptor_lock. An untracked instance stays untouched. */
static struct adaptor_snap *adaptor_snapshot(enum sensor_id sensor, u8 *ctx)
{
	struct adaptor_snap *slots = g_sensors[sensor].adaptors;
	struct adaptor_snap *snap = find_adaptor_snapshot(sensor, ctx);

	if (snap)
		return snap;
	for (u32 i = 0; i < ADAPTOR_SLOTS; i++) {
		if (!slots[i].ctx) {
			slots[i].ctx = ctx;
			slots[i].sensor = sensor;
			return &slots[i];
		}
	}
	return 0;
}

static u64 probe_linetime(u32 llp, u32 pclk)
{
	/* imgsensor_probe rounds up after expressing pclk in kHz. */
	u32 khz = pclk / 1000U;

	return ((u64)llp * 1000000ULL + khz - 1U) / khz;
}

static void mode_cache_values(const u8 *mode, struct sensor_mode_cache *values)
{
	u32 hdr = *(const u32 *)(mode + MODE_HDR);
	u32 exposures = hdr == 0x0b ? 2U : hdr == 0x0c ? 3U : 1U;

	values->llp = *(const u32 *)(mode + MODE_LLP);
	values->fll = *(const u32 *)(mode + MODE_FLL);
	values->width = *(const u16 *)(mode + MODE_WIDTH);
	values->height = *(const u16 *)(mode + MODE_HEIGHT);
	values->mipi_pixel_rate = *(const u32 *)(mode + MODE_MIPI);
	values->max_framerate = *(const u16 *)(mode + MODE_FPS);
	values->pclk = *(const u32 *)(mode + MODE_PCLK);
	values->linetime_in_ns = (u64)values->llp * 1000000000ULL / values->pclk;
	/* GET_PERIOD_BY_SCENARIO packs the readout LLP in the low 16 bits. */
	values->linetime_in_ns_readout = probe_linetime((u16)(values->llp * exposures),
						       values->pclk);
	values->fine_intg_line = *(const u32 *)(mode + MODE_FINE_INTEG_LINE);
	my_memcpy(values->csi_param, mode + MODE_CSI, sizeof(values->csi_param));
}

static int same_cache_fields(const struct sensor_mode_cache *a,
			     const struct sensor_mode_cache *b)
{
	if (a->llp != b->llp || a->fll != b->fll || a->width != b->width ||
	    a->height != b->height || a->mipi_pixel_rate != b->mipi_pixel_rate ||
	    a->max_framerate != b->max_framerate || a->pclk != b->pclk ||
	    a->linetime_in_ns != b->linetime_in_ns ||
	    a->linetime_in_ns_readout != b->linetime_in_ns_readout ||
	    a->fine_intg_line != b->fine_intg_line)
		return 0;
	for (u32 i = 0; i < ARRAY_SIZE(a->csi_param); i++)
		if (a->csi_param[i] != b->csi_param[i])
			return 0;
	return 1;
}

static void write_cache_fields(volatile struct sensor_mode_cache *dst,
			       const struct sensor_mode_cache *src)
{
	dst->llp = src->llp;
	dst->fll = src->fll;
	dst->width = src->width;
	dst->height = src->height;
	dst->mipi_pixel_rate = src->mipi_pixel_rate;
	dst->max_framerate = src->max_framerate;
	dst->pclk = src->pclk;
	dst->linetime_in_ns = src->linetime_in_ns;
	dst->linetime_in_ns_readout = src->linetime_in_ns_readout;
	dst->fine_intg_line = src->fine_intg_line;
	for (u32 i = 0; i < ARRAY_SIZE(src->csi_param); i++)
		dst->csi_param[i] = src->csi_param[i];
}

static void sync_adaptor_modes(u8 *ctx, enum sensor_id sensor)
{
	const struct sensor_config *cfg = &configs[sensor];
	struct sensor_mode_cache *first = (void *)(ctx + ADAPTOR_MODES);
	u32 mode_cnt = *(const u32 *)(ctx + ADAPTOR_MODE_COUNT);
	struct adaptor_snap *snap;

	if (*(const u64 *)(ctx + ADAPTOR_SUBDRV) != g_sensors[sensor].entry ||
	    !mode_cnt || mode_cnt > 30U || first->id != 0U)
		return;

	snap = adaptor_snapshot(sensor, ctx);
	if (!snap)
		return;
	for (u32 i = 0; i < cfg->patch_count; i++) {
		u32 scene = cfg->modes[i].scene;
		struct cache_snap *cache = &snap->modes[i];
		const struct mode_patch *mode = &g_sensors[sensor].modes[i];
		struct sensor_mode_cache *am = first;
		struct sensor_mode_cache patched;

		while (am < first + mode_cnt && am->id != scene)
			am++;
		if (am == first + mode_cnt)
			continue;
		mode_cache_values(mode->patched, &patched);
		if (!cache->saved) {
			struct sensor_mode_cache probed;

			my_memcpy(&cache->original, am, sizeof(*am));
			write_cache_fields(&probed, &patched);
			probed.linetime_in_ns = probe_linetime(patched.llp, patched.pclk);
			/* An adaptor bound after publication may have cached the patched ABI. */
			if (same_cache_fields(am, &probed)) {
				mode_cache_values(mode->original, &cache->original);
				cache->original.linetime_in_ns =
					probe_linetime(cache->original.llp, cache->original.pclk);
			}
			cache->saved = 1;
		}
		if (!same_cache_fields(am, &patched))
			write_cache_fields(am, &patched);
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
			_printk("\x01" "6x90_dcg_helper_v4: allowed CSI dt=0x2d in vcinfo (hits=%d)\n", hits);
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
	int sensor, hits, updated = 0;

	if (!__atomic_load_n(&g_active, __ATOMIC_ACQUIRE) ||
	    sd < 0xffff000000000000ULL + ADAPTOR_SD)
		return 0;
	if (!open && (!(set || get) || arg2 < 0xffff000000000000ULL || *(const u32 *)arg2 == 0U))
		return 0;
	ctx = (u8 *)(sd - ADAPTOR_SD);
	sensor = adaptor_sensor(ctx);
	if (sensor < 0)
		return 0;

	hits = __atomic_add_fetch(&g_fmt_hits, 1, __ATOMIC_RELAXED);
	lock_adaptors();
	if (open || set)
		sync_adaptor_modes(ctx, (enum sensor_id)sensor);
	if (open || sensor != IMX989)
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
	original = *(u32 *)(ctx + ADAPTOR_MBUS);
	if (original != target) {
		struct adaptor_snap *snap = adaptor_snapshot(IMX989, ctx);

		if (snap) {
			if (!snap->mbus_saved) {
				snap->orig_mbus = original;
				snap->mbus_saved = 1;
			}
			*(u32 *)(ctx + ADAPTOR_MBUS) = target;
			snap->applied_mbus = target;
			updated = 1;
		}
	}

unlock:
	unlock_adaptors();
	if (updated && hits <= 12)
		_printk("\x01" "6x90_dcg_helper_v4: set adaptor mbus -> 0x%x (hits=%d)\n", target, hits);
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
			_printk("\x01" "6x90_dcg_helper_v4: common_get_frame_desc scen=%u dt=0x%02x pdaf_dt=0x%02x\n",
				scen, g_fd_c16 ? ((u8 *)g_fd_c16)[1] : 0,
				g_fd_c16 ? ((u8 *)g_fd_c16)[11] : 0);
		}
	}
	return 0;
}

static int patch_reg_pair(u16 *tbl, u32 pair_idx, u16 reg, u8 val)
{
	if (tbl[pair_idx * 2] != reg) {
		_printk("\x01" "3x90_dcg_helper_v4: reg mismatch at pair %u: got 0x%04x expected 0x%04x\n",
			pair_idx, tbl[pair_idx * 2], reg);
		return -22;
	}
	tbl[pair_idx * 2 + 1] = val;
	return 0;
}

static int patch_sony(struct mode_patch *patch, u16 reg, u8 value)
{
	u32 words = *(u32 *)(patch->patched + MODE_WORDS);
	int found = 0;

	for (u32 i = 0; i < words; i += 2) {
		if (patch->table[i] == reg) {
			patch->table[i + 1] = value;
			found = 1;
		}
	}
	return found ? 0 : -22;
}

static u16 sony_byte(const struct mode_patch *patch, u16 reg)
{
	u32 words = *(const u32 *)(patch->patched + MODE_WORDS);

	for (u32 i = 0; i < words; i += 2)
		if (patch->table[i] == reg)
			return patch->table[i + 1];
	return 0;
}

static int patch_sony_u16(struct mode_patch *patch, u16 high, u16 value)
{
	int err = patch_sony(patch, high, (u8)(value >> 8));

	return err | patch_sony(patch, high + 1, (u8)value);
}

static int patch_s5kgd2(struct mode_patch *patch, u16 reg, u16 value)
{
	u32 words = *(u32 *)(patch->patched + MODE_WORDS);
	u32 start = words;

	for (u32 i = 0; i < words; i += 2)
		if (patch->table[i] == 0x6028 && patch->table[i + 1] == 0x4000)
			start = i + 2;
	for (u32 i = start; i < words; i += 2) {
		if (patch->table[i] == reg) {
			patch->table[i + 1] = value;
			return 0;
		}
	}
	return -22;
}

static int prepare_dcg(struct mode_patch *patch, const u8 *m0, u64 anchor)
{
	u16 *g_dcg_c16 = patch->table;
	u8 *m = patch->patched;
	int err = 0;

	g_fd_c16 = *(u8 **)(m + MODE_FD);
	if ((u64)g_fd_c16 != anchor + 0x3c2e ||
	    *(u32 *)(m + MODE_FD_COUNT) != 2 || g_fd_c16[1] != 0x2b)
		return -22;

	/* v3.9 DCG register edits and companion sequence. */
	err |= patch_reg_pair(g_dcg_c16, 0, 0x0112, 0x0e);
	err |= patch_reg_pair(g_dcg_c16, 1, 0x0113, 0x0e);
	err |= patch_reg_pair(g_dcg_c16, 3, 0x0342, 0xa5);
	err |= patch_reg_pair(g_dcg_c16, 4, 0x0343, 0xa0);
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
	err |= patch_reg_pair(g_dcg_c16, 116, 0x0204, 0x3c);
	err |= patch_reg_pair(g_dcg_c16, 117, 0x0205, 0x00);
	err |= patch_reg_pair(g_dcg_c16, 161, 0x3087, 0x32);
	g_dcg_c16[346] = 0x3170; g_dcg_c16[347] = 0x01;
	g_dcg_c16[348] = 0x3171; g_dcg_c16[349] = 0x00;
	g_dcg_c16[350] = 0x3172; g_dcg_c16[351] = 0x10;
	my_memcpy(g_dcg_c16 + 352, dcg_companion, sizeof(dcg_companion));

	*(u32 *)(m + MODE_WORDS) = 368;
	*(u32 *)(m + 0x1c) = *(const u32 *)(m0 + 0x1c);
	*(u32 *)(m + MODE_LLP) = 42400;
	*(u32 *)(m + 0x3c) = *(const u32 *)(m0 + 0x3c);
	*(u32 *)(m + 0x44) = *(const u32 *)(m0 + 0x44);
	*(u32 *)(m + 0x48) = *(const u32 *)(m0 + 0x48);
	*(u32 *)(m + MODE_FINE_INTEG_LINE) = *(const u32 *)(m0 + MODE_FINE_INTEG_LINE);
	*(u8 *)(m + 0xbc) = 0x17;
	*(u32 *)(m + 0xc0) = 1024;
	*(u32 *)(m + 0xc4) = 4096;
	for (u32 i = 0; i < ARRAY_SIZE(fd_offsets); i++)
		g_orig_fd_c16[i] = g_fd_c16[fd_offsets[i]];
	return err;
}

static int prepare_tele_crop(struct mode_patch *patch, const u8 *mode0)
{
	const u16 w = 7680, h = 4320;
	const u16 x0 = ((8192 - w) / 2) & ~3U;
	const u16 y0 = ((6144 - h) / 2) & ~3U;
	const u16 winsize[] = { 8192, 6144, x0, y0, w, h, w, h, 0, 0, w, h, 0, 0, w, h };
	u8 *m = patch->patched;
	u8 *fd = *(u8 **)(patch->original + MODE_FD);
	int shared = 0;
	int err;

	if (!fd || *(u32 *)(patch->original + MODE_FD_COUNT) != 1 ||
	    fd[1] != 0x2b || *(u16 *)(fd + 4) != 8192 || *(u16 *)(fd + 6) != 6144)
		return -22;
	for (u32 i = 0; i < configs[IMX758].mode_count; i++)
		if (i != 13U && *(u8 *const *)(mode0 + i * MODE_STRIDE + MODE_FD) == fd)
			shared = 1;

	/* Stock m13 has its own single entry; isolate it if the pointer is shared. */
	if (shared) {
		my_memcpy(g_m13_fd, fd, sizeof(g_m13_fd));
		*(u16 *)(g_m13_fd + 4) = w;
		*(u16 *)(g_m13_fd + 6) = h;
		fd = g_m13_fd;
	} else {
		g_m13_fd_live = fd;
		g_m13_orig_w = *(u16 *)(fd + 4);
		g_m13_orig_h = *(u16 *)(fd + 6);
	}
	*(u8 **)(m + MODE_FD) = fd;
	*(u32 *)(m + MODE_FD_COUNT) = 1;
	my_memcpy(m + MODE_WINSIZE, winsize, sizeof(winsize));

	err = patch_sony_u16(patch, 0x0344, x0);
	err |= patch_sony_u16(patch, 0x0346, y0);
	err |= patch_sony_u16(patch, 0x0348, x0 + w - 1);
	err |= patch_sony_u16(patch, 0x034a, y0 + h - 1);
	err |= patch_sony_u16(patch, 0x0408, 0);
	err |= patch_sony_u16(patch, 0x040a, 0);
	err |= patch_sony_u16(patch, 0x040c, w);
	err |= patch_sony_u16(patch, 0x040e, h);
	err |= patch_sony_u16(patch, 0x034c, w);
	err |= patch_sony_u16(patch, 0x034e, h);
	return err;
}

static int prepare_sony_pll(struct mode_patch *patch, enum sensor_id sensor,
			    const struct mode_config *cfg, u64 *pclk_hw)
{
	u8 *m = patch->patched;
	int err = 0;

	if (cfg->ivt || cfg->ivt_div) {
		u32 ivt = cfg->ivt;
		u32 r0301 = sensor == IMX663 ? 5U : sony_byte(patch, 0x0301);
		u32 r0303 = cfg->ivt_div ? cfg->ivt_div : sony_byte(patch, 0x0303);
		u32 r0305 = sony_byte(patch, 0x0305);
		u64 factor = sensor == IMX989 ? 32ULL : 4ULL;

		if (!r0301 || !r0303 || !r0305)
			return -22;
		if (cfg->ivt)
			err |= patch_sony_u16(patch, 0x0306, cfg->ivt);
		else
			ivt = sony_byte(patch, 0x0306) * 256U + sony_byte(patch, 0x0307);
		if (cfg->ivt_div)
			err |= patch_sony(patch, 0x0303, cfg->ivt_div);
		if (!ivt)
			return -22;
		*pclk_hw = 26000000ULL * factor * ivt / (r0301 * r0303 * r0305);
	}

	if (!cfg->op)
		return err;

	u32 r030b = cfg->op_div ? cfg->op_div : sony_byte(patch, 0x030b);
	u32 r030d = sony_byte(patch, 0x030d);

	if (!r030b || !r030d)
		return -22;
	err |= patch_sony_u16(patch, 0x030e, cfg->op);
	if (cfg->op_div)
		err |= patch_sony(patch, 0x030b, cfg->op_div);

	if (sensor == IMX989) {
		u32 eff = (cfg->op * 3U) / (r030b * r030d);

		*(u32 *)(m + MODE_MIPI) = (u32)(26000000ULL * 48U * cfg->op /
						 (70U * r030b * r030d));
		err |= patch_sony(patch, 0x084f, (u8)((eff * 32U + 182U) / 365U));
		err |= patch_sony(patch, 0x0851, (u8)((eff * 25U + 182U) / 365U));
		err |= patch_sony(patch, 0x0853, (u8)((eff * 47U + 182U) / 365U));
	} else {
		static const struct { u16 reg; u8 value; } tx[] = {
			{ 0x080b, 0xff }, { 0x080d, 0x9f }, { 0x080e, 0x01 },
			{ 0x080f, 0x2f }, { 0x0811, 0x9f }, { 0x0813, 0x9f },
			{ 0x0815, 0x9f }, { 0x0817, 0xaf }, { 0x0819, 0x8f },
			{ 0x0824, 0x01 }, { 0x0825, 0x0f },
		};
		u32 mipi = (u32)(104000000ULL * cfg->op / (10U * r030b * r030d));
		u32 lane_mbps = (u32)((u64)mipi * 10U / 4000000U);
		u32 budget = 224000U / lane_mbps;
		u32 trail_cap = budget < 50U ? 32U : budget - 18U;
		u32 trail = *(const u32 *)(patch->original + MODE_CSI);

		*(u32 *)(m + MODE_MIPI) = mipi;
		*(u32 *)(m + MODE_CSI) = trail > trail_cap ? trail_cap : trail;
		for (u32 i = 0; i < ARRAY_SIZE(tx); i++)
			err |= patch_sony(patch, tx[i].reg, tx[i].value);
		if (cfg->scene == 9) {
			err |= patch_sony(patch, 0x3093, 0x01);
			err |= patch_sony(patch, 0x3479, 0x00);
		}
	}
	return err;
}

static int prepare_timing(struct mode_patch *patch, enum sensor_id sensor,
			  const struct mode_config *cfg)
{
	static const u8 alignments[] = { 4, 1, 2, 2 };
	static const u8 margins[] = { 48, 64, 8, 16 };
	u8 *m = patch->patched;
	u64 pclk_hw = *(u32 *)(m + MODE_PCLK);
	u32 llp = *(u32 *)(m + MODE_LLP);
	u32 height = *(u16 *)(m + MODE_HEIGHT);
	u32 align = alignments[sensor];
	u32 margin = margins[sensor];
	u32 min_fll = height + margin;
	u32 fll = cfg->fll;
	u32 cit;
	int err = 0;

	if (sensor == IMX758 && cfg->scene != 5)
		min_fll = height + 136U;
	if (sensor != S5KGD2)
		err = prepare_sony_pll(patch, sensor, cfg, &pclk_hw);
	if (err || !llp || !pclk_hw || !height)
		return -22;
	if (!fll) {
		fll = (u32)(pclk_hw * 10U / ((u64)llp * cfg->fps10));
		if (fll < min_fll)
			fll = min_fll;
		fll = (fll + align - 1U) & ~(align - 1U);
	}
	if (fll < min_fll || fll > 65532U || (fll & (align - 1U)))
		return -22;

	if (sensor == IMX989 && cfg->scene == 20) {
		/* The mode table programs the physical PLL and LLP. Stock timing
		 * calculations use the ratio, so scale the two descriptors together.
		 */
		if (pclk_hw != 6643000000ULL || llp != 42400U)
			return -22;
		*(u32 *)(m + MODE_PCLK) = 3321500000U;
		*(u32 *)(m + MODE_LLP) = 21200U;
	} else {
		if (pclk_hw > 0xffffffffULL)
			return -22;
		*(u32 *)(m + MODE_PCLK) = (u32)pclk_hw;
	}
	*(u32 *)(m + MODE_FLL) = fll;
	*(u16 *)(m + MODE_FPS) = cfg->fps10;
	cit = (fll - margin) & ~(align - 1U);

	if (sensor == S5KGD2) {
		err = patch_s5kgd2(patch, 0x0340, (u16)fll);
		return err | patch_s5kgd2(patch, 0x0202, 0x0100);
	}
	err = patch_sony_u16(patch, 0x0340, (u16)fll);
	return err | patch_sony_u16(patch, 0x0202, (u16)cit);
}

static int prepare_mode(enum sensor_id sensor, u32 idx, u64 anchor)
{
	struct sensor_state *s = &g_sensors[sensor];
	const struct mode_config *cfg = &configs[sensor].modes[idx];
	struct mode_patch *patch = &s->modes[idx];
	u8 *dst = s->mode0 + cfg->scene * MODE_STRIDE;
	const u8 *src = s->mode0 + cfg->source * MODE_STRIDE;
	u8 *m = patch->patched;
	const u16 *table = *(const u16 *const *)src;
	u32 words = *(const u32 *)(src + MODE_WORDS);
	int err = 0;

	if (*(u64 *)dst != anchor + cfg->delta || *(u32 *)(dst + MODE_WORDS) != cfg->words ||
	    !table || !words || (words & 1U) || words > TABLE_WORDS)
		return -22;
	if (sensor == IMX758 && cfg->scene == 13 &&
	    ((u64)table != anchor + 0x6f4 || words != 186))
		return -22;

	patch->live = dst;
	my_memcpy(patch->original, dst, MODE_STRIDE);
	my_memcpy(m, src, MODE_STRIDE);
	my_memcpy(patch->table, table, words * sizeof(u16));
	*(u16 **)m = patch->table;
	/* Patched timing must only be programmed through the full mode table. */
	*(u32 *)(m + MODE_SEAMLESS_GROUP) = 0;
	*(u64 *)(m + MODE_SEAMLESS_TABLE) = 0;
	*(u32 *)(m + MODE_SEAMLESS_LEN) = 0;

	if (sensor == IMX989 && cfg->scene == 20) {
		err = prepare_dcg(patch, s->mode0, anchor);
		err |= patch_sony_u16(patch, 0x0342, 42400);
	} else if (sensor == IMX758 && cfg->scene == 13) {
		err = prepare_tele_crop(patch, s->mode0);
	}
	if (err)
		return err;
	return prepare_timing(patch, sensor, cfg);
}

static int prepare_tables(void)
{
	for (u32 i = 0; i < ARRAY_SIZE(configs); i++) {
		const struct sensor_config *cfg = &configs[i];
		struct sensor_state *s = &g_sensors[i];
		u64 anchor = call_klookup(g_klookup, cfg->anchor_symbol);

		s->entry = call_klookup(g_klookup, cfg->entry_symbol);
		if (!anchor || !s->entry) {
			_printk("\x01" "3x90_dcg_helper_v4: missing sensor symbols for %s\n",
				cfg->entry_symbol);
			return -2;
		}
		s->mode0 = (u8 *)(anchor + (long)cfg->mode0_delta);
		if (*(u64 *)s->mode0 != anchor + cfg->preview_delta ||
		    *(u32 *)(s->mode0 + MODE_WORDS) != cfg->preview_words)
			return -22;
		for (u32 j = 0; j < cfg->patch_count; j++) {
			int ret = prepare_mode((enum sensor_id)i, j, anchor);

			if (ret) {
				_printk("\x01" "3x90_dcg_helper_v4: %s mode %u failed verification\n",
					cfg->entry_symbol, cfg->modes[j].scene);
				return ret;
			}
		}
	}
	g_mode0 = g_sensors[IMX989].mode0;
	return 0;
}

static void write_mode_fields(struct mode_patch *patch, int restore)
{
	const u8 *from = restore ? patch->patched : patch->original;
	const u8 *to = restore ? patch->original : patch->patched;
	u8 *live = patch->live;

	if (!restore)
		*(volatile u32 *)(live + MODE_SEAMLESS_GROUP) = 0;
	/* The table length is published separately. Descriptor pointers use one store. */
	*(volatile u64 *)live = *(const u64 *)to;
	for (u32 off = MODE_SEAMLESS_TABLE; off < MODE_STRIDE; off += sizeof(u32)) {
		if (off == MODE_SEAMLESS_TABLE || off == 0x78 || off == MODE_FD) {
			if (*(const u64 *)(from + off) != *(const u64 *)(to + off))
				*(volatile u64 *)(live + off) = *(const u64 *)(to + off);
			off += sizeof(u32);
		} else if (*(const u32 *)(from + off) != *(const u32 *)(to + off)) {
			*(volatile u32 *)(live + off) = *(const u32 *)(to + off);
		}
	}
	if (restore)
		*(volatile u32 *)(live + MODE_SEAMLESS_GROUP) = *(const u32 *)(to + MODE_SEAMLESS_GROUP);
}

static void write_table_lengths(int restore)
{
	for (u32 i = 0; i < ARRAY_SIZE(configs); i++)
		for (u32 j = 0; j < configs[i].patch_count; j++) {
			struct mode_patch *p = &g_sensors[i].modes[j];
			const u8 *to = restore ? p->original : p->patched;

			*(volatile u32 *)(p->live + MODE_WORDS) = *(const u32 *)(to + MODE_WORDS);
		}
}

static void publish_tables(void)
{
	for (u32 i = 0; i < ARRAY_SIZE(configs); i++)
		for (u32 j = 0; j < configs[i].patch_count; j++)
			write_mode_fields(&g_sensors[i].modes[j], 0);
	for (u32 i = 0; i < ARRAY_SIZE(fd_offsets); i++)
		g_fd_c16[fd_offsets[i]] = dcg_fd_values[i];
	if (g_m13_fd_live) {
		*(u16 *)(g_m13_fd_live + 4) = 7680;
		*(u16 *)(g_m13_fd_live + 6) = 4320;
	}

	__asm__ volatile("dmb ish" ::: "memory");
	/* Drain readers that sampled an original table before publishing larger lengths. */
	wait_rcu();
	write_table_lengths(0);
	__atomic_store_n(&g_active, 1, __ATOMIC_RELEASE);
}

__attribute__((no_sanitize("cfi"), noinline))
static int reg_kp(void *kp_buf, const char *sym, int (*handler)(struct kprobe *, struct pt_regs *), int *flag)
{
	u8 *kp = (u8 *)kp_buf;
	u64 addr = call_klookup(g_klookup, sym);
	int ret;

	if (!addr) {
		_printk("\x01" "4x90_dcg_helper_v4: symbol %s not found for kprobe\n", sym);
		return -2;
	}
	my_memset(kp, 0, 256);
	*(u64 *)(kp + 0x28) = addr;
	*(int (**)(struct kprobe *, struct pt_regs *))(kp + 0x40) = handler;
	ret = register_kprobe((struct kprobe *)kp);
	if (ret == 0)
		*flag = 1;
	else
		_printk("\x01" "3x90_dcg_helper_v4: kprobe %s failed %d\n", sym, ret);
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

static void restore_adaptor_modes(u8 *ctx, enum sensor_id sensor)
{
	const struct sensor_config *cfg = &configs[sensor];
	const struct adaptor_snap *snap = find_adaptor_snapshot(sensor, ctx);
	struct sensor_mode_cache *first = (void *)(ctx + ADAPTOR_MODES);
	u32 mode_cnt = *(const u32 *)(ctx + ADAPTOR_MODE_COUNT);

	if (!mode_cnt || mode_cnt > 30U || first->id != 0U)
		return;
	if (snap && snap->mbus_saved)
		restore_ctx_word((u32 *)(ctx + ADAPTOR_MBUS), snap->applied_mbus,
				 snap->orig_mbus);
	for (u32 i = 0; i < cfg->patch_count; i++) {
		u32 scene = cfg->modes[i].scene;
		const struct mode_patch *mode = &g_sensors[sensor].modes[i];
		struct sensor_mode_cache *am = first;

		while (am < first + mode_cnt && am->id != scene)
			am++;
		if (am == first + mode_cnt)
			continue;
		if (snap && snap->modes[i].saved) {
			write_cache_fields(am, &snap->modes[i].original);
		} else {
			struct sensor_mode_cache probed, stock;

			/* A late-bound adaptor can inherit the descriptors without an open. */
			mode_cache_values(mode->patched, &probed);
			probed.linetime_in_ns = probe_linetime(probed.llp, probed.pclk);
			if (!same_cache_fields(am, &probed))
				continue;
			mode_cache_values(mode->original, &stock);
			stock.linetime_in_ns = probe_linetime(stock.llp, stock.pclk);
			write_cache_fields(am, &stock);
		}
	}
}

__attribute__((no_sanitize("cfi"), noinline))
static int update_bound_adaptor(struct device *dev, void *restore)
{
	u8 *device = (u8 *)dev;
	struct mutex *device_mutex = (struct mutex *)(device + DEVICE_MUTEX);
	struct device *owner;
	u64 sd, entry;
	u8 *ctx;
	int sensor;

	/* Hold the device lock across drvdata validation so unbind cannot free ctx. */
	g_mutex_lock(device_mutex);
	if (*(struct device_driver **)(device + DEVICE_DRIVER) != g_imgsensor_driver ||
	    copy_ctx(g_read_nofault, &sd, device + DEVICE_DRIVER_DATA, sizeof(sd)) ||
	    sd < 0xffff000000000000ULL + ADAPTOR_SD)
		goto unlock_device;
	ctx = (u8 *)(sd - ADAPTOR_SD);
	if (copy_ctx(g_read_nofault, &owner, ctx + ADAPTOR_DEVICE, sizeof(owner)) ||
	    owner != dev ||
	    copy_ctx(g_read_nofault, &entry, ctx + ADAPTOR_SUBDRV, sizeof(entry)))
		goto unlock_device;
	sensor = adaptor_sensor(ctx);
	if (sensor < 0 || entry != g_sensors[sensor].entry)
		goto unlock_device;

	g_mutex_lock((struct mutex *)ctx);
	if (restore) {
		restore_adaptor_modes(ctx, (enum sensor_id)sensor);
	} else {
		lock_adaptors();
		sync_adaptor_modes(ctx, (enum sensor_id)sensor);
		unlock_adaptors();
	}
	g_mutex_unlock((struct mutex *)ctx);
unlock_device:
	g_mutex_unlock(device_mutex);
	return 0;
}

__attribute__((no_sanitize("cfi"), noinline))
static void visit_bound_adaptors(void *restore)
{
	g_driver_for_each_device(g_imgsensor_driver, 0, restore, update_bound_adaptor);
}

static void restore_adaptors(void)
{
	visit_bound_adaptors(g_sensors);
	__asm__ volatile("dmb ish" ::: "memory");
}

static void restore_tables(void)
{
	write_table_lengths(1);
	__asm__ volatile("dmb ish" ::: "memory");
	/* Drain readers that could have sampled the enlarged lengths. */
	wait_rcu();

	for (u32 i = 0; i < ARRAY_SIZE(configs); i++)
		for (u32 j = 0; j < configs[i].patch_count; j++)
			write_mode_fields(&g_sensors[i].modes[j], 1);
	for (u32 i = 0; i < ARRAY_SIZE(fd_offsets); i++)
		g_fd_c16[fd_offsets[i]] = g_orig_fd_c16[i];
	if (g_m13_fd_live) {
		*(u16 *)(g_m13_fd_live + 4) = g_m13_orig_w;
		*(u16 *)(g_m13_fd_live + 6) = g_m13_orig_h;
	}
	__asm__ volatile("dmb ish" ::: "memory");
	wait_rcu();
}

__attribute__((no_sanitize("cfi"), visibility("default")))
int init_module(void)
{
	u64 vcinfo, i2c_driver;
	int ret;

	g_klookup = resolve_klookup();
	if (!g_klookup) {
		_printk("\x01" "3x90_dcg_helper_v4: kallsyms_lookup_name failed\n");
		return -22;
	}

	g_sync_rcu = (void (*)(void))call_klookup(g_klookup, "synchronize_rcu");
	g_read_nofault = (long (*)(void *, const void *, u64))call_klookup(g_klookup, "copy_from_kernel_nofault");
	g_msleep = (void (*)(unsigned int))call_klookup(g_klookup, "msleep");
	g_mutex_lock = (void (*)(struct mutex *))call_klookup(g_klookup, "mutex_lock");
	g_mutex_unlock = (void (*)(struct mutex *))call_klookup(g_klookup, "mutex_unlock");
	g_driver_for_each_device = (typeof(g_driver_for_each_device))
		call_klookup(g_klookup, "driver_for_each_device");
	i2c_driver = call_klookup(g_klookup, "imgsensor:imgsensor_i2c_driver");
	if (!g_sync_rcu || !g_read_nofault || !g_msleep || !g_mutex_lock ||
	    !g_mutex_unlock || !g_driver_for_each_device || !i2c_driver) {
		_printk("\x01" "3x90_dcg_helper_v4: missing lifecycle helpers\n");
		return -2;
	}
	g_imgsensor_driver = (struct device_driver *)(i2c_driver + I2C_DRIVER_DEVICE_DRIVER);

	ret = prepare_tables();
	if (ret < 0)
		return ret;

	vcinfo = call_klookup(g_klookup, "mtk_cam_seninf_get_vcinfo");
	if (!vcinfo) {
		_printk("\x01" "3x90_dcg_helper_v4: missing vcinfo\n");
		return -2;
	}

	if (*(u32 *)(vcinfo + 0x1cc) != 0x7100093f) {
		_printk("\x01" "3x90_dcg_helper_v4: unexpected vcinfo+0x1cc insn 0x%08x\n",
			*(u32 *)(vcinfo + 0x1cc));
		return -22;
	}

	my_memset(g_kp_vcinfo, 0, sizeof(g_kp_vcinfo));
	*(u64 *)((u8 *)g_kp_vcinfo + 0x28) = vcinfo + 0x1cc;
	*(int (**)(struct kprobe *, struct pt_regs *))((u8 *)g_kp_vcinfo + 0x40) = vcinfo_pre_handler;
	ret = register_kprobe((struct kprobe *)g_kp_vcinfo);
	if (ret < 0) {
		_printk("\x01" "3x90_dcg_helper_v4: vcinfo kprobe failed %d\n", ret);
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
		_printk("\x01" "4x90_dcg_helper_v4: optional frame descriptor diagnostics unavailable\n");

	publish_tables();
	visit_bound_adaptors(0);
	_printk("\x01" "6x90_dcg_helper_v4: 14 sensor modes active\n");
	return 0;

fail:
	unregister_probes();
	return ret;
}

__attribute__((no_sanitize("cfi"), visibility("default")))
void cleanup_module(void)
{
	__atomic_store_n(&g_active, 0, __ATOMIC_RELEASE);
	unregister_probes();
	wait_rcu();
	g_msleep(50);
	restore_tables();
	restore_adaptors();
	_printk("\x01" "6x90_dcg_helper_v4: restored stock sensor modes and unloaded (vc=%d fmt=%d fd=%d gain=%d)\n",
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
