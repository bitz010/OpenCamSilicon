extern int _printk(const char *fmt, ...);

struct kprobe_min {
    unsigned char hlist[16];
    unsigned char list[16];
    unsigned long nmissed;
    void *addr;
    const char *symbol_name;
    unsigned int offset;
    unsigned int pad0;
    void *pre_handler;
    void *post_handler;
    unsigned char rest[48];
};

extern int register_kprobe(struct kprobe_min *p);
extern void unregister_kprobe(struct kprobe_min *p);

__attribute__((no_sanitize("cfi"), noinline))
static unsigned long call_klookup(void *fn, const char *sym) {
    unsigned long (*f)(const char *) = (unsigned long (*)(const char *))fn;
    return f(sym);
}

__attribute__((visibility("default")))
int init_module(void) {
    struct kprobe_min kp;
    unsigned char *p = (unsigned char *)&kp;
    int i, ret;
    void *klookup = 0;

    for (i = 0; i < (int)sizeof(kp); i++) p[i] = 0;
    kp.symbol_name = "kallsyms_lookup_name";

    ret = register_kprobe(&kp);
    if (ret < 0) {
        _printk("\0016kprobe_probe: register_kprobe failed ret=%d\n", ret);
        return -22;
    }
    klookup = kp.addr;
    unregister_kprobe(&kp);

    _printk("\0016kprobe_probe: klookup=%d vcinfo=%d setvc=%d imx989=%d\n",
            klookup != 0,
            klookup ? (call_klookup(klookup, "mtk_cam_seninf_get_vcinfo") != 0) : 0,
            klookup ? (call_klookup(klookup, "mtk_cam_seninf_set_vc") != 0) : 0,
            klookup ? (call_klookup(klookup, "imx989pd2242_mipi_raw_entry") != 0) : 0);
    return 0;
}

__attribute__((visibility("default")))
void cleanup_module(void) {
    _printk("\0016kprobe_probe: unloaded cleanly\n");
}

void *__keep_for_cfi[2] = { (void *)init_module, (void *)cleanup_module };
