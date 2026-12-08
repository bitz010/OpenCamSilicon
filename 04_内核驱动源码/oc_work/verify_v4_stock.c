/* Host lifecycle test. Run with verify_v4_stock.py. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "helper.c"

struct relocation { unsigned int section, offset, target, value; };
struct symbol { const char *name; unsigned int section, value; };
#include "stock.h"

static u8 *sections[3];
static u8 *original_data;
static size_t data_size;
static int probe_count, teardown, restore_walk, reject_reads;
static u32 vcinfo_insn[0x1d0 / sizeof(u32)];
static u8 devices[ARRAY_SIZE(configs) + 8][0x390] __attribute__((aligned(8)));
static u8 contexts[ARRAY_SIZE(devices)][0x1ef0] __attribute__((aligned(8)));
static u8 originals[sizeof(contexts)];

static void mock_rcu(void)
{
	if (teardown == 1) {
		assert(!probe_count);
		teardown = 2;
	}
}

static void mock_msleep(unsigned int ms)
{
	assert(ms == 50 && teardown == 2);
	teardown = 3;
}

static long mock_nofault(void *dst, const void *src, u64 size)
{
	if (reject_reads &&
	    (const u8 *)src == contexts[IMX989] + ADAPTOR_SUBDRV)
		return -14;
	memcpy(dst, src, size);
	return 0;
}

static void mock_mutex(struct mutex *mutex)
{
	assert(mutex);
}

static int mock_walk(struct device_driver *driver, struct device *start,
		     void *restore, int (*fn)(struct device *, void *))
{
	assert(driver == g_imgsensor_driver && !start);
	if (restore) {
		assert(teardown == 3);
		assert(!memcmp(original_data, sections[0], data_size));
		restore_walk++;
	}
	for (size_t i = 0; i < ARRAY_SIZE(devices); i++)
		assert(!fn((struct device *)devices[i], restore));
	return 0;
}

static u64 lookup(const char *name)
{
	if (!strcmp(name, "synchronize_rcu")) return (u64)mock_rcu;
	if (!strcmp(name, "msleep")) return (u64)mock_msleep;
	if (!strcmp(name, "copy_from_kernel_nofault")) return (u64)mock_nofault;
	if (!strcmp(name, "driver_for_each_device")) return (u64)mock_walk;
	if (!strcmp(name, "mutex_lock") || !strcmp(name, "mutex_unlock")) return (u64)mock_mutex;
	if (!strcmp(name, "mtk_cam_seninf_get_vcinfo")) return (u64)vcinfo_insn;
	if (!strncmp(name, "imgsensor:", 10))
		name += 10;
	for (size_t i = 0; i < ARRAY_SIZE(symbols); i++)
		if (!strcmp(name, symbols[i].name))
			return (u64)(sections[symbols[i].section] + symbols[i].value);
	static const char *const hooks[] = {
		"set_gain", "imgsensor_open", "imgsensor_enum_frame_interval",
		"imgsensor_enum_mbus_code", "imgsensor_set_pad_format",
		"imgsensor_get_pad_format", "common_get_frame_desc",
	};
	for (size_t i = 0; i < ARRAY_SIZE(hooks); i++)
		if (!strcmp(name, hooks[i]))
			return 0x20000U + i * 4;
	return 0;
}

int _printk(const char *fmt, ...)
{
	(void)fmt;
	return 0;
}

int register_kprobe(struct kprobe *kp)
{
	u8 *bytes = (u8 *)kp;
	const char *name = *(const char **)(bytes + 0x30);
	if (name) {
		assert(!strcmp(name, "kallsyms_lookup_name"));
		*(u64 *)(bytes + 0x28) = (u64)lookup;
	}
	probe_count++;
	return 0;
}

void unregister_kprobe(struct kprobe *kp)
{
	assert(kp && probe_count > 0);
	probe_count--;
}

static void seed_cache(u8 *context, const u8 *modes, u32 count, int marker)
{
	struct sensor_mode_cache *cache = (void *)(context + ADAPTOR_MODES);
	for (u32 i = 0; i < count; i++) {
		const u8 *m = modes + i * 0xd8;
		u32 clk = *(const u32 *)(m + 0x24);
		u32 llp = *(const u32 *)(m + 0x28);
		u32 hdr = *(const u32 *)(m + 0x20);
		u32 readout_llp = (u16)(llp * (hdr == 11 ? 2 : hdr == 12 ? 3 : 1));
		struct sensor_mode_cache *c = cache + i;

		if (!clk || !llp)
			continue;
		c->id = i;
		c->llp = llp;
		c->fll = *(const u32 *)(m + 0x2c);
		c->width = *(const u16 *)(m + 0x68);
		c->height = *(const u16 *)(m + 0x6a);
		c->mipi_pixel_rate = *(const u32 *)(m + 0x34);
		c->max_framerate = *(const u16 *)(m + 0x30);
		c->pclk = clk;
		c->linetime_in_ns = ((u64)llp * 1000000 + clk / 1000 - 1) / (clk / 1000);
		c->linetime_in_ns_readout = ((u64)readout_llp * 1000000 + clk / 1000 - 1) / (clk / 1000);
		c->fine_intg_line = *(const u32 *)(m + 0x84);
		memcpy(c->csi_param, m + 0x90, 28);
		if (marker) {
			c->cust_pixel_rate = 0x12345678;
			c->esd_reset_by_user = 1;
			c->csi_param[5] = 0x76543210;
		}
	}
}

static void check_modes(void)
{
	static const u8 scenes[][7] = {{7, 9, 11, 12, 17, 18, 20}, {5, 9, 12, 13}, {5, 6}, {10}};
	static const u32 targets[][7] = {{1200, 300, 500, 600, 440, 900, 500}, {480, 190, 450, 240}, {480, 1200}, {900}};
	static const u32 frame_lengths[][7] = {
		{2864, 6340, 3804, 3320, 4528, 3496, 3136}, {2304, 6323, 3214, 4550},
		{2388, 1150}, {1956},
	};
	static const char *const names[] = {"IMX989", "IMX758", "IMX663", "S5KGD2"};
	u32 checked = 0;

	for (u32 s = 0; s < ARRAY_SIZE(configs); s++) {
		const struct sensor_config *cfg = &configs[s];
		u8 reference[sizeof(contexts[0])] __attribute__((aligned(8))) = {0};
		seed_cache(reference, g_sensors[s].mode0, cfg->mode_count, 0);
		for (u32 i = 0; i < cfg->patch_count; i++) {
			const struct mode_patch *p = &g_sensors[s].modes[i];
			u32 scene = scenes[s][i];
			const u8 *m = p->live;
			u32 fll = *(const u32 *)(m + 0x2c), cit;
			const struct sensor_mode_cache *cache = (void *)(contexts[s] + ADAPTOR_MODES + scene * 96);
			struct sensor_mode_cache *expected = (void *)(reference + ADAPTOR_MODES + scene * 96);

			assert(cfg->modes[i].scene == scene);
			assert(*(const u16 **)(m) == p->table);
			assert(!memcmp(m, p->patched, MODE_STRIDE));
			assert(!*(const u32 *)(m + 0x0c) && !*(const u64 *)(m + 0x10) &&
			       !*(const u32 *)(m + 0x18));
			assert(*(const u16 *)(m + 0x30) == targets[s][i]);
			assert(fll == frame_lengths[s][i]);
			if (s == S5KGD2) {
				int found = 0;
				for (u32 j = 0; j + 1 < *(const u32 *)(m + 8); j += 2)
					if (p->table[j] == 0x0340 && p->table[j + 1] == fll)
						found = 1;
				assert(found);
			} else {
				cit = sony_byte(p, 0x0202) * 256 + sony_byte(p, 0x0203);
				assert(cit && cit < fll);
				assert(sony_byte(p, 0x0340) * 256U + sony_byte(p, 0x0341) == fll);
				if (s == IMX989 && scene == 7)
					assert(cit == 2816 && *(const u32 *)(m + 0x28) == 11168);
			}
			expected->cust_pixel_rate = 0x12345678;
			expected->esd_reset_by_user = 1;
			expected->linetime_in_ns = (u64)expected->llp * 1000000000 / expected->pclk;
			assert(!memcmp(cache, expected, sizeof(*cache)));
			if (s == IMX758 && scene != 5)
				assert(cache->csi_param[0] == (scene == 9 ? 62U : 67U));
			if (s == IMX758 && (scene == 12 || scene == 13)) {
				assert(*(const u32 *)(p->original + 0x0c) == 1);
				assert(*(const u64 *)(p->original + 0x10));
				assert(*(const u32 *)(p->original + 0x18) == (scene == 12 ? 56U : 54U));
			}
			printf("PASS %s m%u FLL=%u cache=%lu/%lu ns trail=%u\n",
			       names[s], scene, fll, cache->linetime_in_ns,
			       cache->linetime_in_ns_readout, cache->csi_param[0]);
			checked++;
		}
	}
	assert(checked == 14);
}

static void check_m20(void)
{
	const struct mode_patch *p = &g_sensors[IMX989].modes[6];
	const u8 *mode = p->live;
	u32 llp = *(const u32 *)(mode + 0x28), clk = *(const u32 *)(mode + 0x24);
	u32 fll = *(const u32 *)(mode + 0x2c), step = *(const u32 *)(mode + 0x40);
	const u32 request[] = {240, 300, 500}, raw[] = {6528, 5222, 3133};
	const u32 expected[] = {6528, 5220, 3136};
	const u64 physical_clk = 6643000000UL;

	assert(llp == 21200 && clk == 3321500000U && fll == 3136 && step == 4);
	assert(sony_byte(p, 0x0306) * 256U + sony_byte(p, 0x0307) == 511);
	assert(sony_byte(p, 0x0342) == 0xa5 && sony_byte(p, 0x0343) == 0xa0);
	assert(sony_byte(p, 0x0202) * 256U + sony_byte(p, 0x0203) == 3088);
	assert(physical_clk * llp == (u64)clk * 42400);
	assert(!*(const u32 *)(mode + 0x88));
	for (u64 shutter = 0; shutter <= 65535; shutter++)
		assert(shutter * llp * 1000000 / clk ==
		       shutter * 42400 * 1000000 / physical_clk);
	for (u32 i = 0; i < ARRAY_SIZE(request); i++) {
		u32 lines = (clk / request[i]) * 10U / llp;
		assert(lines == raw[i]);
		lines = lines / step * step;
		if (lines < fll)
			lines = fll;
		lines = (lines + step - 1) / step * step;
		assert(lines == expected[i]);
		printf("PASS m20 %.0f fps -> %u lines -> %.6f fps\n",
		       request[i] / 10.0, lines, physical_clk / (42400.0 * lines));
	}
}

int main(void)
{
	for (size_t i = 0; i < ARRAY_SIZE(sections); i++) {
		FILE *file = fopen(stock_paths[i], "rb");
		assert(file && !fseek(file, 0, SEEK_END));
		long size = ftell(file);
		assert(size > 0 && !fseek(file, 0, SEEK_SET));
		sections[i] = malloc(size);
		assert(sections[i] && fread(sections[i], 1, size, file) == (size_t)size);
		fclose(file);
		if (!i) data_size = size;
	}
	for (size_t i = 0; i < ARRAY_SIZE(relocations); i++) {
		const struct relocation *r = &relocations[i];
		u8 *target = sections[r->target] + r->value;
		memcpy(sections[r->section] + r->offset, &target, sizeof(target));
	}
	original_data = malloc(data_size);
	assert(original_data);
	memcpy(original_data, sections[0], data_size);
	vcinfo_insn[0x1cc / 4] = 0x7100093f;
	for (u32 i = 0; i < ARRAY_SIZE(devices); i++) {
		u32 s = i < ARRAY_SIZE(configs) ? i : IMX989;
		const struct sensor_config *cfg = &configs[s];
		const u8 *mode0 = (const u8 *)(lookup(cfg->anchor_symbol) + cfg->mode0_delta);
		*(u64 *)(contexts[i] + ADAPTOR_SUBDRV) = lookup(cfg->entry_symbol);
		*(u32 *)(contexts[i] + ADAPTOR_MODE_COUNT) = cfg->mode_count;
		*(u32 *)(contexts[i] + ADAPTOR_MBUS) = 0x300f;
		*(u8 **)(contexts[i] + ADAPTOR_DEVICE) = devices[i];
		*(u8 **)(devices[i] + DEVICE_DRIVER_DATA) = contexts[i] + ADAPTOR_SD;
		if (i < ARRAY_SIZE(configs))
			*(u64 *)(devices[i] + DEVICE_DRIVER) = lookup("imgsensor_i2c_driver") + 0x38;
		seed_cache(contexts[i], mode0, cfg->mode_count, i < ARRAY_SIZE(configs));
	}
	memcpy(originals, contexts, sizeof(contexts));
	assert(!init_module() && probe_count == 8);
	check_modes();
	check_m20();
	assert(!*(u32 *)(g_sensors[IMX989].modes[0].original + 0x0c));

	struct pt_regs regs = {0};
	u32 format[5] = {0, 0, 0, 0, 0x1014301cU};
	regs.regs[0] = (u64)(contexts[IMX989] + ADAPTOR_SD);
	regs.regs[2] = (u64)format;
	struct sensor_mode_cache *m20 = (void *)(contexts[IMX989] + ADAPTOR_MODES + 20 * 96);
	m20->linetime_in_ns = 42;
	int hits = g_fmt_hits;
	pad_pre_handler((struct kprobe *)g_kp_pad_set, &regs);
	pad_pre_handler((struct kprobe *)g_kp_enum_fi, &regs);
	pad_pre_handler((struct kprobe *)g_kp_enum_mbus, &regs);
	assert(m20->linetime_in_ns == 42 && g_fmt_hits == hits);
	pad_pre_handler((struct kprobe *)g_kp_open, &regs);
	assert(m20->linetime_in_ns == 6382);
	format[0] = 1;
	m20->linetime_in_ns_readout = 42;
	pad_pre_handler((struct kprobe *)g_kp_pad_set, &regs);
	assert(m20->linetime_in_ns_readout == 6383);
	assert(*(u32 *)(contexts[IMX989] + ADAPTOR_MBUS) == 0x301c);

	/* Bind fresh stock-probed caches with and without a subsequent open. */
	for (u32 i = ARRAY_SIZE(configs); i < ARRAY_SIZE(devices); i++) {
		*(struct device_driver **)(devices[i] + DEVICE_DRIVER) = g_imgsensor_driver;
		seed_cache(contexts[i], g_sensors[IMX989].mode0, configs[IMX989].mode_count, 0);
	}
	for (u32 i = ARRAY_SIZE(configs); i + 1 < ARRAY_SIZE(devices); i++) {
		regs.regs[0] = (u64)(contexts[i] + ADAPTOR_SD);
		pad_pre_handler((struct kprobe *)g_kp_open, &regs);
		assert(find_adaptor_snapshot(IMX989, contexts[i]));
	}
	assert(!find_adaptor_snapshot(IMX989, contexts[ARRAY_SIZE(devices) - 1]));

	reject_reads = 1;
	update_bound_adaptor((struct device *)devices[IMX989], g_sensors);
	assert(m20->pclk == 3321500000U);
	reject_reads = 0;
	teardown = 1;
	cleanup_module();
	assert(teardown == 3 && restore_walk == 1 && !probe_count);
	assert(!memcmp(original_data, sections[0], data_size));
	assert(!memcmp(originals, contexts, sizeof(contexts)));
	puts("PASS byte-for-byte restoration, nofault rejection, TRY/ENUM, unload order");
}
