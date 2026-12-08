struct kprobe;
struct pt_regs;
int init_module(void) { return 0; }
void cleanup_module(void) {}
void *arr[2] = { (void*)init_module, (void*)cleanup_module };
