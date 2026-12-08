// SPDX-License-Identifier: GPL-2.0
/* Debug probe: resolve imx989pd2242 symbols and dump mode struct for verification */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;

struct kprobe;
struct pt_regs;

extern int _printk(const char *fmt, ...);
extern int register_kprobe(struct kprobe *p);
extern void unregister_kprobe(struct kprobe *p);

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
	u8 kp[256];
	u64 addr = 0;
	int ret;

	my_memset(kp, 0, sizeof(kp));
	*(const char **)(kp + 0x30) = "kallsyms_lookup_name";
	ret = register_kprobe((struct kprobe *)kp);
	if (ret < 0)
		return 0;
	addr = *(u64 *)(kp + 0x28);
	unregister_kprobe((struct kprobe *)kp);
	return addr;
}

__attribute__((no_sanitize("cfi"), visibility("default")))
int init_module(void)
{
	u64 klookup = resolve_klookup();
	u16 *prev_set, *cap_set;
	u64 entry, delta;
	u8 *m0, *m1;
	u16 *fdp, *fdc;

	if (!klookup) {
		_printk("\x01" "3dcg_debug: kallsyms_lookup_name failed\n");
		return -22;
	}
	_printk("\x01" "6dcg_debug: klookup=%px\n", (void *)klookup);

	prev_set = (u16 *)call_klookup(klookup, "imx989pd2242_preview_setting");
	cap_set = (u16 *)call_klookup(klookup, "imx989pd2242_capture_setting");
	entry = call_klookup(klookup, "imx989pd2242_mipi_raw_entry");

	_printk("\x01" "6dcg_debug: prev_set=%px cap_set=%px entry=%px\n",
		prev_set, cap_set, (void *)entry);

	if (!prev_set || !cap_set || !entry) {
		_printk("\x01" "3dcg_debug: symbol lookup failed\n");
		return 0; /* return 0 so module loads and can be rmmod'd */
	}

	delta = (u64)cap_set - (u64)prev_set;
	_printk("\x01" "6dcg_debug: delta=0x%llx (expected 0x334)\n", delta);

	m0 = (u8 *)prev_set - 0x11e8;
	m1 = m0 + 0xd8;
	fdp = (u16 *)((u8 *)prev_set + 0x320);
	fdc = (u16 *)((u8 *)prev_set + 0x5d8);

	_printk("\x01" "6dcg_debug: m0=%px m1=%px fdp=%px fdc=%px\n", m0, m1, fdp, fdc);

	/* Dump the actual values at the check points */
	_printk("\x01" "6dcg_debug: m0[0x00] (u64)=%px expected=%px (prev_set)\n",
		(void *)*(u64 *)(m0 + 0x00), prev_set);
	_printk("\x01" "6dcg_debug: m0[0x08] (u32)=%u expected=350\n",
		*(u32 *)(m0 + 0x08));
	_printk("\x01" "6dcg_debug: m1[0x00] (u64)=%px expected=%px (cap_set)\n",
		(void *)*(u64 *)(m1 + 0x00), cap_set);
	_printk("\x01" "6dcg_debug: m1[0x08] (u32)=%u expected=338\n",
		*(u32 *)(m1 + 0x08));
	_printk("\x01" "6dcg_debug: m0[0xb0] (u64)=%px expected=%px (fdp)\n",
		(void *)*(u64 *)(m0 + 0xb0), fdp);
	_printk("\x01" "6dcg_debug: fdp[0]=0x%04x expected=0x002b\n", fdp[0]);
	_printk("\x01" "6dcg_debug: m1[0xb0] (u64)=%px expected=%px (fdc)\n",
		(void *)*(u64 *)(m1 + 0xb0), fdc);
	_printk("\x01" "6dcg_debug: fdc[0]=0x%04x expected=0x002b\n", fdc[0]);

	/* Also dump some bytes around m0 for structure analysis */
	_printk("\x01" "6dcg_debug: m0 hex dump (0x00-0x1f):\n");
	for (int i = 0; i < 32; i += 8) {
		_printk("\x01" "6  +0x%02x: %02x%02x%02x%02x %02x%02x%02x%02x\n", i,
			m0[i+0], m0[i+1], m0[i+2], m0[i+3],
			m0[i+4], m0[i+5], m0[i+6], m0[i+7]);
	}
	_printk("\x01" "6dcg_debug: m0 hex dump (0xa0-0xbf):\n");
	for (int i = 0xa0; i < 0xc0; i += 8) {
		_printk("\x01" "6  +0x%02x: %02x%02x%02x%02x %02x%02x%02x%02x\n", i,
			m0[i+0], m0[i+1], m0[i+2], m0[i+3],
			m0[i+4], m0[i+5], m0[i+6], m0[i+7]);
	}

	/* Dump m1 same offsets */
	_printk("\x01" "6dcg_debug: m1 hex dump (0x00-0x1f):\n");
	for (int i = 0; i < 32; i += 8) {
		_printk("\x01" "6  +0x%02x: %02x%02x%02x%02x %02x%02x%02x%02x\n", i,
			m1[i+0], m1[i+1], m1[i+2], m1[i+3],
			m1[i+4], m1[i+5], m1[i+6], m1[i+7]);
	}
	_printk("\x01" "6dcg_debug: m1 hex dump (0xa0-0xbf):\n");
	for (int i = 0xa0; i < 0xc0; i += 8) {
		_printk("\x01" "6  +0x%02x: %02x%02x%02x%02x %02x%02x%02x%02x\n", i,
			m1[i+0], m1[i+1], m1[i+2], m1[i+3],
			m1[i+4], m1[i+5], m1[i+6], m1[i+7]);
	}

	/* Try scanning backwards from prev_set for the mode pointer */
	_printk("\x01" "6dcg_debug: scanning for mode0 (ptr to prev_set) in range prev_set-0x2000..prev_set:\n");
	for (int off = 0x1000; off <= 0x2000; off += 8) {
		u8 *candidate = (u8 *)prev_set - off;
		if (*(u64 *)candidate == (u64)prev_set) {
			_printk("\x01" "6dcg_debug: FOUND mode0 at prev_set-0x%x (%px)\n", off, candidate);
			/* dump context */
			for (int j = 0; j < 0x20; j += 8) {
				_printk("\x01" "6  +0x%02x: %02x%02x%02x%02x %02x%02x%02x%02x\n", j,
					candidate[j+0], candidate[j+1], candidate[j+2], candidate[j+3],
					candidate[j+4], candidate[j+5], candidate[j+6], candidate[j+7]);
			}
		}
	}

	return 0;
}

__attribute__((no_sanitize("cfi"), visibility("default")))
void cleanup_module(void)
{
	_printk("\x01" "6dcg_debug: unloaded\n");
}

void *__keep_for_cfi[3] = {
	(void *)init_module,
	(void *)cleanup_module,
	(void *)call_klookup
};
