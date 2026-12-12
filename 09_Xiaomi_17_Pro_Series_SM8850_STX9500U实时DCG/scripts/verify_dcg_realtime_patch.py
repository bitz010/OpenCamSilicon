#!/usr/bin/env python3
"""Unicorn ARM64 full verification of real-time DCG ratio & LOFIC floor code cave
in Xiaomi 17 Pro STX9500U wide_i.so & wide_ii.so.
"""
from __future__ import annotations

import math
import struct
from unicorn import UC_HOOK_INTR
from unicorn import arm64_const as reg
from replay_exposure import Arm, BASE, F, U, X, ROOT

CTRL_PATH = "/data/vendor/camera/pandora_dcg_ctrl.bin"
MAGIC = 0x31474344  # 'DCG1'

DCG14_MODES = {3, 11, 14, 17, 26, 29}
LOFIC_MODES = {4, 12, 18, 27}
ALL_DCG_MODES = DCG14_MODES | LOFIC_MODES

HCG_MAX = {
    3: 255.0, 11: 255.0, 17: 255.0,
    12: 255.0, 18: 255.0, 27: 255.0,
    4: 96.0, 26: 96.0,
    14: 63.75, 29: 63.75,
}
LCG_MIN = {29: 2.5}


class VirtualCtrlFS:
    def __init__(self):
        self.payload: bytes | None = None
        self.open_fds: dict[int, int] = {}
        self.next_fd = 42
        self.calls = 0

    def set_ctrl(self, mode: int, dcg_ratio: float, lofic_min: float = 0.0):
        self.payload = struct.pack("<IIff", MAGIC, mode, dcg_ratio, lofic_min)

    def hook_svc(self, uc, intno, user_data):
        # Linux AArch64 SVC #0
        nr = uc.reg_read(X[8])
        if nr == 56:  # openat(dirfd, pathname, flags, mode)
            path_ptr = uc.reg_read(X[1])
            raw = bytes(uc.mem_read(path_ptr, 64)).split(b"\x00", 1)[0].decode("ascii", errors="replace")
            self.calls += 1
            if raw == CTRL_PATH and self.payload is not None:
                fd = self.next_fd
                self.next_fd += 1
                self.open_fds[fd] = 0
                uc.reg_write(X[0], fd)
            else:
                uc.reg_write(X[0], (-2) & 0xFFFFFFFFFFFFFFFF)  # -ENOENT
        elif nr == 63:  # read(fd, buf, count)
            fd = uc.reg_read(X[0])
            buf = uc.reg_read(X[1])
            cnt = uc.reg_read(X[2])
            if fd in self.open_fds and self.payload is not None:
                pos = self.open_fds[fd]
                chunk = self.payload[pos : pos + cnt]
                uc.mem_write(buf, chunk)
                self.open_fds[fd] = pos + len(chunk)
                uc.reg_write(X[0], len(chunk))
            else:
                uc.reg_write(X[0], (-9) & 0xFFFFFFFFFFFFFFFF)  # -EBADF
        elif nr == 57:  # close(fd)
            fd = uc.reg_read(X[0])
            self.open_fds.pop(fd, None)
            uc.reg_write(X[0], 0)
        else:
            raise RuntimeError(f"Unexpected ARM64 syscall nr={nr}")


def call_calc(arm: Arm, idx: int, long_g: float, short_g: float, adrc: float, lofic_ratio: float = 11.2, hdr_decline: float = 1.0):
    src, out = BASE + 0x10000, BASE + 0x12000
    p, e = bytearray(512), bytearray(512)
    struct.pack_into("<fIfIfII", p, 0, long_g, 1000, long_g, 1000, short_g, 1000, idx)
    struct.pack_into("<f", e, 0x6C, adrc)
    struct.pack_into("<f", e, 0x7C, lofic_ratio)
    struct.pack_into("<f", e, 0x98, hdr_decline)
    arm.w(src, p)
    arm.w(out, e)
    rv = arm.run(0x4030, out, src)
    assert rv & 1, f"CalculateExposure failed for M{idx}"
    ret = bytes(arm.uc.mem_read(out, 512))
    return dict(
        long_ag=F(ret, 0x00), long_code=U(ret, 0x04),
        short_ag=F(ret, 0x10), short_code=U(ret, 0x14),
        mid_ag=F(ret, 0x20), mid_code=U(ret, 0x24),
        long_ispg=F(ret, 0x30), mid_ispg=F(ret, 0x34), short_ispg=F(ret, 0x38),
        sensor_cg=F(ret, 0x78),
    )


def verify_vendor(so_name: str, stock_dir: str = "odm-camera/lib64/camera"):
    stock_so = ROOT / stock_dir / so_name
    patch_so = ROOT / "ksu_dcg16_lock/module/payload" / so_name
    arm_stock = Arm(stock_so)
    arm_patch = Arm(patch_so)

    vfs = VirtualCtrlFS()
    arm_patch.uc.hook_add(UC_HOOK_INTR, vfs.hook_svc)

    checks = 0

    # 1. Fail-closed & Stock-passthrough tests: missing file, Auto mode=0, corrupt magic, truncated, NaN, negative
    fail_payloads = [
        ("missing", None),
        ("auto_mode0", struct.pack("<IIff", MAGIC, 0, 16.0, 0.0)),
        ("bad_magic", struct.pack("<IIff", 0xDEADBEEF, 1, 16.0, 1.0)),
        ("short_read", b"DCG1\x01\x00"),
        ("nan_ratio", struct.pack("<IIff", MAGIC, 1, float("nan"), float("nan"))),
        ("neg_ratio", struct.pack("<IIff", MAGIC, 1, -4.0, -2.0)),
    ]
    for label, raw_p in fail_payloads:
        vfs.payload = raw_p
        for idx in sorted(ALL_DCG_MODES):
            for adrc in (1.0, 8.0, 16.0, 24.0):
                for g in (1.0, 4.0, 16.0, 64.0):
                    short_g = max(1.0, g / 4.0) if idx in LOFIC_MODES else g
                    st = call_calc(arm_stock, idx, g, short_g, adrc)
                    pt = call_calc(arm_patch, idx, g, short_g, adrc)
                    assert st == pt, f"{so_name} [{label}] M{idx} g={g} adrc={adrc} mismatch:\n  pt={pt}\n  st={st}"
                    checks += 1

    # 2. Real-time Fixed DCG ratio sweep (1x..16x + out-of-range clamp 0.5x->1.0x & 32x->16.0x)
    ratio_cases = [
        (0.5, 1.0), (1.0, 1.0), (2.0, 2.0), (4.0, 4.0), (6.5, 6.5),
        (8.0, 8.0), (10.0, 10.0), (12.0, 12.0), (16.0, 16.0), (32.0, 16.0),
    ]
    for req_r, exp_r in ratio_cases:
        vfs.set_ctrl(1, req_r, 0.0)
        for idx in sorted(ALL_DCG_MODES):
            hcg_cap = HCG_MAX[idx]
            lcg_min = LCG_MIN.get(idx, 1.0)
            for adrc in (1.0, 8.0, 20.0):
                for g in (1.0, 2.5, 6.0, 15.9375, 48.0, 128.0):
                    short_g = max(1.4, g / 4.0) if idx in LOFIC_MODES else g
                    res = call_calc(arm_patch, idx, g, short_g, adrc)
                    hcg_ag = res["mid_ag"] if idx in LOFIC_MODES else res["short_ag"]
                    lcg_ag = res["long_ag"]
                    assert res["sensor_cg"] == 10.0
                    if g >= lcg_min:
                        # Stock calculates HCG from input long_g * ratio (clamped to hcg_cap),
                        # while LCG saturates independently at its mode ceiling (48x / 31.875x / 128x).
                        expected_hcg = min(hcg_cap, exp_r * g)
                        assert abs(hcg_ag - expected_hcg) < 0.025, (
                            f"{so_name} M{idx} req={req_r} exp={exp_r} g={g} adrc={adrc}: "
                            f"HCG={hcg_ag} LCG={lcg_ag} expected_hcg={expected_hcg}"
                        )
                        if abs(lcg_ag - g) < 0.02 and exp_r * g <= hcg_cap:
                            assert abs((hcg_ag / lcg_ag) - exp_r) < 0.015, (
                                f"{so_name} M{idx} real ratio {hcg_ag/lcg_ag} != {exp_r}"
                            )
                    # LOFIC short channel must remain stock when lofic_min=0.0
                    if idx in LOFIC_MODES:
                        st = call_calc(arm_stock, idx, g, short_g, adrc)
                        assert res["short_ag"] == st["short_ag"] and res["short_code"] == st["short_code"]
                    checks += 1

    # 3. Real-time LOFIC min analog gain floor sweep (1.0x..15.9375x + clamp 99x->15.9375x)
    lofic_cases = [(1.0, 0x80), (1.4, 0xB3), (2.0, 0x100), (4.0, 0x200), (15.9375, 0x7F8), (99.0, 0x7F8)]
    for req_lmin, exp_q7 in lofic_cases:
        vfs.set_ctrl(1, 16.0, req_lmin)
        for idx in sorted(LOFIC_MODES):
            # Feed short_g=1.0 (below floor) to verify exact floor clamping
            res = call_calc(arm_patch, idx, 2.0, 1.0, 8.0)
            assert res["short_code"] == exp_q7, (
                f"{so_name} M{idx} lofic_min={req_lmin}: got short_code={hex(res['short_code'])}, want {hex(exp_q7)}"
            )
            assert abs(res["short_ag"] - (exp_q7 / 128.0)) < 1e-4
            # Feed short_g=8.0 when req_lmin<=4.0 to verify normal gain above floor still tracks 8.0x
            if req_lmin <= 4.0:
                res2 = call_calc(arm_patch, idx, 2.0, 8.0, 8.0)
                assert res2["short_code"] == 0x400, f"{so_name} M{idx} above-floor short_code={hex(res2['short_code'])}"
            checks += 1

    # 4. All 29 non-DCG modes must remain 100% bit-exact even with fixed 16x + lofic_min=1.0x active
    vfs.set_ctrl(1, 16.0, 1.0)
    non_dcg_checks = 0
    for idx in range(39):
        if idx in ALL_DCG_MODES:
            continue
        for g in (1.0, 2.5, 15.9375, 64.0, 255.0):
            st = call_calc(arm_stock, idx, g, g, 10.0)
            pt = call_calc(arm_patch, idx, g, g, 10.0)
            assert st == pt, f"{so_name} non-DCG M{idx} g={g} regressed!"
            non_dcg_checks += 1

    assert len(vfs.open_fds) == 0, f"FD leak detected! open_fds={vfs.open_fds}"
    print(f"[PASS] {so_name}: {checks} DCG/LOFIC/fail-closed checks + {non_dcg_checks} non-DCG checks = 0 diffs (syscalls={vfs.calls}, fd_leaks=0)")


if __name__ == "__main__":
    verify_vendor("com.qti.sensor.pandora_ofilm_stx9500u_wide_i.so", "odm-camera/lib64/camera")
    verify_vendor("com.qti.sensor.pandora_sunny_stx9500u_wide_ii.so", "odm-camera/lib64/camera")
    verify_vendor("com.qti.sensor.popsicle_ofilm_stx9500u_wide_i.so", "popsicle_stock/dcg-popsicle-stock")
    verify_vendor("com.qti.sensor.popsicle_semco_stx9500u_wide_ii.so", "popsicle_stock/dcg-popsicle-stock")
    print("ALL 4 DRIVERS (17 PRO + 17 PRO MAX) UNICORN VERIFICATIONS PASSED 100%!")
