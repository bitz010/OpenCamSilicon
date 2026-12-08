extern int _printk(const char *fmt, ...);

struct pt_regs;
struct kprobe {
    unsigned char hlist[16];
    unsigned char list[16];
    unsigned long nmissed;
    void *addr;
    const char *symbol_name;
    unsigned int offset;
    unsigned int pad0;
    int (*pre_handler)(struct kprobe *, struct pt_regs *);
    void *post_handler;
    unsigned char rest[48];
};

extern int register_kprobe(struct kprobe *p);
extern void unregister_kprobe(struct kprobe *p);

static volatile int pre_hits = 0;

static int test_pre_handler(struct kprobe *p, struct pt_regs *regs) {
    (void)p; (void)regs;
    pre_hits++;
    return 0;
}

__attribute__((no_sanitize("cfi"), noinline))
static unsigned long call_klookup(void *fn, const char *sym) {
    unsigned long (*f)(const char *) = (unsigned long (*)(const char *))fn;
    return f(sym);
}

__attribute__((visibility("default")))
int init_module(void) {
    struct kprobe kp, kp2;
    unsigned char *p;
    int i, ret;
    void *klookup = 0;
    unsigned long vc = 0;

    p = (unsigned char *)&kp;
    for (i = 0; i < (int)sizeof(kp); i++) p[i] = 0;
    kp.symbol_name = "kallsyms_lookup_name";
    ret = register_kprobe(&kp);
    if (ret < 0) return -22;
    klookup = kp.addr;
    unregister_kprobe(&kp);
    if (!klookup) return -2;

    p = (unsigned char *)&kp2;
    for (i = 0; i < (int)sizeof(kp2); i++) p[i] = 0;
    kp2.symbol_name = "mtk_get_gpu_loading"; /* pick harmless symbol or kallsyms_lookup_name itself */
    kp2.symbol_name = "kallsyms_lookup_name";
    kp2.pre_handler = test_pre_handler;
    ret = register_kprobe(&kp2);
    if (ret < 0) {
        _printk("\0016kprobe_pre_test: kp2 failed %d\n", ret);
        return ret;
    }
    vc = call_klookup(klookup, "mtk_cam_seninf_get_vcinfo");
    unregister_kprobe(&kp2);
    _printk("\0016kprobe_pre_test: pre_hits=%d vc_resolved=%d\n", pre_hits, vc != 0);
    return 0;
}

__attribute__((visibility("default")))
void cleanup_module(void) {
    _printk("\0016kprobe_pre_test: unloaded\n");
}

void *__keep_for_cfi[3] = {
    (void *)init_module,
    (void *)cleanup_module,
    (void *)test_pre_handler
};
