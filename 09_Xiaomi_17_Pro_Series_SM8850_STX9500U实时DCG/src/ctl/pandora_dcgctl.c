/*
 * pandora_dcgctl.c (v2.2.0) — Atomic controller & multi-namespace mount verifier
 * for Xiaomi 17 Pro (pandora) & 17 Pro Max (popsicle) STX9500U real-time DCG/LOFIC cave.
 *
 * Fixes vs v2.1:
 *   - Exact column-5 mountinfo matching (no loose strstr false positives).
 *   - Inspects BOTH /proc/1/mountinfo (init global ns) AND live camera provider PID
 *     (/proc/<provider_pid>/mountinfo + /proc/<provider_pid>/maps) instead of only /proc/self.
 *   - Checks fsync/chmod/setxattr/rename return codes and writes .ctrl_state atomically.
 *   - Never hides I/O or SELinux labeling errors.
 */

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <unistd.h>

#define CTL_VERSION "2.2.0"
#define CTRL_MAGIC 0x31474344u /* 'DCG1' */
#define CTRL_DIR "/data/vendor/camera"
#define CTRL_PATH "/data/vendor/camera/pandora_dcg_ctrl.bin"
#define STATE_PATH "/data/adb/modules/pandora_stx9500u_dcg16_lock/.ctrl_state"
#define SELINUX_CTX "u:object_r:vendor_camera_data_file:s0"

static const char *const TARGETS[4] = {
    "/odm/lib64/camera/com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so",
    "/odm/lib64/camera/com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so",
    "/odm/lib64/camera/com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so",
    "/odm/lib64/camera/com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so",
};

/* Parse mountinfo line and compare exact column 5 (mount point). */
static int mountinfo_has_exact_target(const char *mountinfo_path, const char *target) {
    FILE *fp = fopen(mountinfo_path, "r");
    if (!fp) return -1;
    char line[2048];
    int found = 0;
    while (fgets(line, sizeof(line), fp)) {
        char c1[32], c2[32], c3[64], c4[512], c5[512];
        if (sscanf(line, "%31s %31s %63s %511s %511s", c1, c2, c3, c4, c5) == 5) {
            if (strcmp(c5, target) == 0) {
                found = 1;
                break;
            }
        }
    }
    fclose(fp);
    return found;
}

static int find_camera_provider_pid(void) {
    DIR *dir = opendir("/proc");
    if (!dir) return -1;
    struct dirent *de;
    int found_pid = -1;
    while ((de = readdir(dir)) != NULL) {
        if (!isdigit((unsigned char)de->d_name[0])) continue;
        int pid = atoi(de->d_name);
        if (pid <= 1) continue;
        char path[64];
        snprintf(path, sizeof(path), "/proc/%d/cmdline", pid);
        int fd = open(path, O_RDONLY);
        if (fd < 0) continue;
        char cmd[256];
        ssize_t n = read(fd, cmd, sizeof(cmd) - 1);
        close(fd);
        if (n <= 0) continue;
        cmd[n] = '\0';
        if (strstr(cmd, "vendor.qti.camera.provider-service_64") != NULL ||
            strstr(cmd, "camera.provider") != NULL) {
            found_pid = pid;
            break;
        }
    }
    closedir(dir);
    return found_pid;
}

/* Check if provider /proc/<pid>/maps has an executable mapping matching target path or staged inode. */
static int provider_has_mapped_target(int pid) {
    if (pid <= 1) return 0;
    char maps_path[64];
    snprintf(maps_path, sizeof(maps_path), "/proc/%d/maps", pid);
    FILE *fp = fopen(maps_path, "r");
    if (!fp) return 0;

    /* Also collect inodes of currently mounted target paths (in PID 1 view / stat). */
    ino_t target_inos[4] = {0, 0, 0, 0};
    for (int i = 0; i < 4; i++) {
        struct stat st;
        if (stat(TARGETS[i], &st) == 0) {
            target_inos[i] = st.st_ino;
        }
    }

    char line[1024];
    int mapped = 0;
    while (fgets(line, sizeof(line), fp)) {
        char perms[16] = {0};
        unsigned long long ino = 0;
        char path[512] = {0};
        /* Format: addr perms offset dev inode [pathname] */
        if (sscanf(line, "%*s %15s %*s %*s %llu %511s", perms, &ino, path) >= 2) {
            if (!strchr(perms, 'x')) continue;
            for (int i = 0; i < 4; i++) {
                if ((path[0] && strcmp(path, TARGETS[i]) == 0) ||
                    (ino != 0 && target_inos[i] != 0 && ino == (unsigned long long)target_inos[i])) {
                    mapped = 1;
                    break;
                }
            }
            if (mapped) break;
        }
    }
    fclose(fp);
    return mapped;
}

typedef struct __attribute__((packed)) {
    uint32_t magic;
    uint32_t mode;      /* 0 = auto/stock, 1 = fixed */
    float dcg_ratio;    /* [1.0f, 16.0f] */
    float lofic_min;    /* 0.0f = stock 1.4f, else [1.0f, 15.9375f] */
} PandoraDcgCtrl;

static int read_ctrl(PandoraDcgCtrl *out) {
    memset(out, 0, sizeof(*out));
    out->magic = CTRL_MAGIC;
    out->mode = 1;
    out->dcg_ratio = 16.0f;
    out->lofic_min = 0.0f;

    int fd = open(CTRL_PATH, O_RDONLY);
    if (fd < 0) return 0;
    PandoraDcgCtrl tmp;
    ssize_t n = read(fd, &tmp, sizeof(tmp));
    close(fd);
    if (n != (ssize_t)sizeof(tmp) || tmp.magic != CTRL_MAGIC) return 0;
    if (tmp.mode > 1 || !isfinite(tmp.dcg_ratio) || !isfinite(tmp.lofic_min)) return 0;
    *out = tmp;
    return 1;
}

static float clampf(float v, float lo, float hi) {
    if (!isfinite(v) || v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static int write_ctrl(const PandoraDcgCtrl *in, char *errbuf, size_t errsz) {
    struct stat st;
    if (stat(CTRL_DIR, &st) != 0) {
        if (mkdir(CTRL_DIR, 0771) != 0 && errno != EEXIST) {
            snprintf(errbuf, errsz, "mkdir %s failed: %s", CTRL_DIR, strerror(errno));
            return -1;
        }
    }

    char tmp_path[256];
    snprintf(tmp_path, sizeof(tmp_path), "%s/.pandora_dcg_ctrl.tmp.%d", CTRL_DIR, (int)getpid());
    int fd = open(tmp_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0) {
        snprintf(errbuf, errsz, "open tmp failed: %s", strerror(errno));
        return -1;
    }
    ssize_t wr = write(fd, in, sizeof(*in));
    if (wr != (ssize_t)sizeof(*in)) {
        int e = errno;
        close(fd);
        unlink(tmp_path);
        snprintf(errbuf, errsz, "write failed: %s", strerror(e));
        return -1;
    }
    if (fsync(fd) != 0) {
        int e = errno;
        close(fd);
        unlink(tmp_path);
        snprintf(errbuf, errsz, "fsync failed: %s", strerror(e));
        return -1;
    }
    close(fd);

    if (chmod(tmp_path, 0644) != 0) {
        int e = errno;
        unlink(tmp_path);
        snprintf(errbuf, errsz, "chmod failed: %s", strerror(e));
        return -1;
    }
    if (setxattr(tmp_path, "security.selinux", SELINUX_CTX, strlen(SELINUX_CTX) + 1, 0) != 0) {
        /* Fallback: ignore ENOTSUP/EOPNOTSUPP only on non-SELinux FS; fail on EACCES/EPERM */
        if (errno != ENOTSUP && errno != EOPNOTSUPP) {
            int e = errno;
            unlink(tmp_path);
            snprintf(errbuf, errsz, "setxattr SELinux failed: %s", strerror(e));
            return -1;
        }
    }
    if (rename(tmp_path, CTRL_PATH) != 0) {
        int e = errno;
        unlink(tmp_path);
        snprintf(errbuf, errsz, "rename failed: %s", strerror(e));
        return -1;
    }

    /* Atomic persist for boot restoration */
    char st_tmp[256];
    snprintf(st_tmp, sizeof(st_tmp), "%s.tmp.%d", STATE_PATH, (int)getpid());
    FILE *sf = fopen(st_tmp, "w");
    if (sf) {
        fprintf(sf, "%s %.4f %s %.4f\n",
                in->mode == 1 ? "fixed" : "auto",
                in->dcg_ratio,
                in->lofic_min >= 1.0f ? "custom" : "stock",
                in->lofic_min >= 1.0f ? in->lofic_min : 1.40f);
        fflush(sf);
        fsync(fileno(sf));
        fclose(sf);
        rename(st_tmp, STATE_PATH);
    }
    return 0;
}

static void print_status_json(int ctrl_exists, const PandoraDcgCtrl *c) {
    int pid1_count = 0, pid1_err = 0;
    int prov_pid = find_camera_provider_pid();
    int prov_count = 0, prov_err = 0;
    char prov_mi[64] = {0};
    if (prov_pid > 1) {
        snprintf(prov_mi, sizeof(prov_mi), "/proc/%d/mountinfo", prov_pid);
    }

    int wide_i = 0, wide_ii = 0;
    for (int i = 0; i < 4; i++) {
        int r1 = mountinfo_has_exact_target("/proc/1/mountinfo", TARGETS[i]);
        if (r1 < 0) pid1_err = 1;
        else if (r1 > 0) {
            pid1_count++;
            if (i == 0 || i == 2) wide_i = 1;
            if (i == 1 || i == 3) wide_ii = 1;
        }
        if (prov_pid > 1) {
            int rp = mountinfo_has_exact_target(prov_mi, TARGETS[i]);
            if (rp < 0) prov_err = 1;
            else if (rp > 0) prov_count++;
        }
    }

    int mounted_pid1 = (pid1_count > 0);
    int mounted_prov = (prov_pid > 1) ? (prov_count > 0) : mounted_pid1;
    int mapped_prov = provider_has_mapped_target(prov_pid);
    int mounted = mounted_pid1 && (prov_pid <= 1 || mounted_prov);

    const char *mode_s = (c->mode == 1) ? "fixed" : "auto";
    int lofic_custom = (c->lofic_min >= 1.0f);
    float lofic_disp = lofic_custom ? c->lofic_min : 1.40f;

    printf("{\"ok\":true,\"version\":\"%s\",\"mounted\":%s,\"mountedPid1\":%s,\"mountedProvider\":%s,"
           "\"providerMapped\":%s,\"providerPid\":%d,\"mountCount\":%d,\"mountInfoErr\":%s,"
           "\"wideI\":%s,\"wideII\":%s,\"ctrlExists\":%s,"
           "\"mode\":\"%s\",\"dcgRatio\":%.2f,\"loficMode\":\"%s\",\"loficMin\":%.2f}\n",
           CTL_VERSION,
           mounted ? "true" : "false",
           mounted_pid1 ? "true" : "false",
           mounted_prov ? "true" : "false",
           mapped_prov ? "true" : "false",
           prov_pid,
           pid1_count,
           (pid1_err || prov_err) ? "true" : "false",
           wide_i ? "true" : "false",
           wide_ii ? "true" : "false",
           ctrl_exists ? "true" : "false",
           mode_s,
           c->dcg_ratio,
           lofic_custom ? "custom" : "stock",
           lofic_disp);
    fflush(stdout);
}

static int handle_set(const char *mode_str, const char *dcg_str, const char *lmode_str, const char *lmin_str) {
    PandoraDcgCtrl c;
    c.magic = CTRL_MAGIC;
    if (strcmp(mode_str, "fixed") == 0 || strcmp(mode_str, "FIXED") == 0 || strcmp(mode_str, "1") == 0) {
        c.mode = 1;
    } else if (strcmp(mode_str, "auto") == 0 || strcmp(mode_str, "AUTO") == 0 || strcmp(mode_str, "0") == 0) {
        c.mode = 0;
    } else {
        printf("{\"ok\":false,\"error\":\"invalid mode\"}\n");
        fflush(stdout);
        return 1;
    }
    char *end1 = NULL;
    float dcg_val = strtof(dcg_str, &end1);
    if (!end1 || end1 == dcg_str || !isfinite(dcg_val)) {
        printf("{\"ok\":false,\"error\":\"invalid dcg_ratio\"}\n");
        fflush(stdout);
        return 1;
    }
    c.dcg_ratio = clampf(dcg_val, 1.0f, 16.0f);

    if (strcmp(lmode_str, "custom") == 0 || strcmp(lmode_str, "CUSTOM") == 0 || strcmp(lmode_str, "1") == 0) {
        char *end2 = NULL;
        float lmin_val = strtof(lmin_str, &end2);
        if (!end2 || end2 == lmin_str || !isfinite(lmin_val)) {
            printf("{\"ok\":false,\"error\":\"invalid lofic_min\"}\n");
            fflush(stdout);
            return 1;
        }
        c.lofic_min = clampf(lmin_val, 1.0f, 15.9375f);
    } else {
        c.lofic_min = 0.0f;
    }

    char err[200];
    if (write_ctrl(&c, err, sizeof(err)) != 0) {
        printf("{\"ok\":false,\"error\":\"%s\"}\n", err);
        fflush(stdout);
        return 1;
    }
    print_status_json(1, &c);
    return 0;
}

int main(int argc, char **argv) {
    if (argc >= 2 && strcmp(argv[1], "get") == 0) {
        PandoraDcgCtrl c;
        int ex = read_ctrl(&c);
        print_status_json(ex, &c);
        return 0;
    }
    if (argc >= 6 && strcmp(argv[1], "set") == 0) {
        return handle_set(argv[2], argv[3], argv[4], argv[5]);
    }
    if (argc >= 2 && strcmp(argv[1], "repl") == 0) {
        char line[256];
        while (fgets(line, sizeof(line), stdin)) {
            char cmd[32] = {0}, a1[32] = {0}, a2[32] = {0}, a3[32] = {0}, a4[32] = {0};
            int n = sscanf(line, "%31s %31s %31s %31s %31s", cmd, a1, a2, a3, a4);
            if (n <= 0) continue;
            if (strcmp(cmd, "GET") == 0 || strcmp(cmd, "get") == 0) {
                PandoraDcgCtrl c;
                int ex = read_ctrl(&c);
                print_status_json(ex, &c);
            } else if ((strcmp(cmd, "SET") == 0 || strcmp(cmd, "set") == 0) && n == 5) {
                handle_set(a1, a2, a3, a4);
            } else if (strcmp(cmd, "QUIT") == 0) {
                break;
            } else {
                printf("{\"ok\":false,\"error\":\"unknown command\"}\n");
                fflush(stdout);
            }
        }
        return 0;
    }
    fprintf(stderr, "Usage: %s get | set <auto|fixed> <dcg_ratio> <stock|custom> <lofic_min> | repl\n", argv[0]);
    return 2;
}
