"""Build the v85 KernelSU ZIP from the assembled module and Sol-1 staging."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


WORK = Path(__file__).resolve().parent.parent
MODULE = WORK / 'module_v85'
STAGING = WORK / 'staging'
ARCHIVE = 'X17-AllInOne-LOFIC-AllLens-ISZ-OS4-v85.zip'
ORIGINAL = WORK.parent / 'records/v84-recovery-20261030/original/X17-DCG16-LOFIC-OS4-v84-offline-preview15.zip'
CORPUS = Path('<CORPUS_ROOT>') if os.name == 'nt' else Path('<CORPUS_ROOT>')
CAMERA = '/odm/lib64/camera'
TARGETS = {
    'provider': '/odm/lib64/libmicamera_aidl_provider.so',
    'ndk': '/system/lib64/libcamera2ndk.so',
    'wide': f'{CAMERA}/com.qti.sensor.nezha_semco_ovx10500u_wide_i.so',
    'wide-mode': f'{CAMERA}/com.qti.sensormodule.nezha_semco_ovx10500u_wide_i.bin',
    'tele-mode': f'{CAMERA}/com.qti.sensormodule.nezha_semco_s5khpe_tele_i.bin',
    'ultra-mode': f'{CAMERA}/com.qti.sensormodule.nezha_ofilm_s5kjn5_ultra_i.bin',
    'front-mode': f'{CAMERA}/com.qti.sensormodule.nezha_sunny_ov50m_front_i.bin',
    'front': f'{CAMERA}/com.qti.sensor.nezha_sunny_ov50m_front_i.so',
    'camx': '/odm/etc/camera/camxoverridesettings.txt',
    'chi': '/odm/lib64/hw/com.qti.chi.override.so',
    'core': '/odm/lib64/hw/camera.qcom.core.so',
}
RELEASE_PINS = WORK / 'tools/release-payload-v85.sha256'
ORIGINAL_PINS = {
    'wide-mode': 'dd38771f4aa864fda6b80933da794c2097eef8ee12fc748f5189fd98a656e613',
    'tele-mode': '563f1eda3f90cd5c808ecc9fc908bf4391ab84d9416ecb2edd591b77f754b504',
    'ultra-mode': 'f2ab01334f9d95508c824d057598cf6f3dc884e27a126686a70de728548d001a',
    'front-mode': '0a01f60273960511621471b8a3d316bb81aaee640499a3d4b0232f446145cb14',
    'front': '75a515c3b67f2fffd96383aab293365bdfd7cf554f1e38218fa1f6ececee63c5',
    'camx': '6f4acc343efcb009e74f582009ead2842e2df72f0285bec7d1a547cac50feb11',
    'chi': '71f92c120b33330d77942ad66818d69a74b1ee12ceb5d339019a027c2b1f7112',
    'core': '4ebacc7a4f39dddf2d77e05ca275ca84553b108d8bebb6bbfd6679fdc34dd606',
}
TEXT_SUFFIXES = {'.sh', '.plan', '.txt', '.sha256', '.prop', '.md', '.json', '.cl', '.js', '.html', '.css'}
TEXT_NAMES = {'index', 'skip_mount'}
STAGING_DIRS = ('v84', 'sensors', 'modes', 'camx', 'exp', 'chi', 'core')
ORIGINAL_PAYLOAD = {'provider.so', 'sensor.so', 'ndk.so', 'fusion.spv', 'los-full-port.cl',
                    'parameters.bin', 'observed-routing-160.bin', 'enumerate', 'x17ctl'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_text(path, value):
    path.write_bytes(value.encode('utf-8'))


def baseline(original):
    entries = {path: digest for digest, path in
               map(str.split, original.read('baseline.sha256').decode().splitlines())}
    odm = CORPUS / 'x17u_all_lenses/odm_bins'
    for source in sorted(odm.iterdir()):
        if source.is_file() and source.suffix in ('.bin', '.so') and source.name.startswith('com.qti.sensor'):
            path = f'{CAMERA}/{source.name}'
            digest = sha(source.read_bytes())
            if entries.get(path, digest) != digest:
                raise ValueError(f'Original v84 baseline disagrees with corpus for {path}')
            entries[path] = digest
    entries[TARGETS['camx']] = sha((CORPUS / 'live_nezha_test/stock_backup/camxoverridesettings.txt').read_bytes())
    entries[TARGETS['core']] = '4ebacc7a4f39dddf2d77e05ca275ca84553b108d8bebb6bbfd6679fdc34dd606'
    for key, pin in ORIGINAL_PINS.items():
        if entries.get(TARGETS[key]) != pin:
            raise ValueError(f'Stock reference missing or mismatched for {TARGETS[key]} ({pin})')
    if any(not re.fullmatch(r'[0-9a-f]{64}', digest) for digest in entries.values()):
        raise ValueError('Stock baseline contains an invalid SHA-256')
    write_text(MODULE / 'baseline.sha256', ''.join(f'{digest}  {path}\n' for path, digest in entries.items()))
    return entries


def release_pins():
    pins = {}
    for line in RELEASE_PINS.read_text(encoding='utf-8').splitlines():
        digest, rel = line.split('  ', 1)
        if not re.fullmatch(r'[0-9a-f]{64}', digest) or rel in pins:
            raise ValueError(f'Invalid or duplicate release pin for {rel}')
        pins[rel] = digest
    return pins


def verify_release_payload(data_by_path, pins):
    for rel in sorted(data_by_path.keys() | pins.keys()):
        if rel not in data_by_path:
            raise ValueError(f'Missing release payload: {rel}')
        if rel not in pins or sha(data_by_path[rel]) != pins[rel]:
            raise ValueError(f'Release payload SHA-256 mismatch: {rel}')


def collect(original, pins):
    desired = {f'payload/{name}': original.read(f'payload/{name}') for name in ORIGINAL_PAYLOAD}
    for directory in STAGING_DIRS:
        for source in sorted((STAGING / directory).rglob('*')):
            if not source.is_file():
                continue
            rel = source.relative_to(STAGING).as_posix()
            if source.is_symlink() or not re.fullmatch(r'[A-Za-z0-9_./+-]+', rel):
                raise ValueError(f'Unsafe staged payload path {rel}')
            if source.name.endswith(('.tmp', '.part', '.new')):
                continue
            desired[f'payload/{rel}'] = source.read_bytes()

    controller = {p.relative_to(MODULE).as_posix(): p.read_bytes()
                  for p in (MODULE / 'controller').rglob('*.apk')}
    verify_release_payload({**desired, **controller}, pins)

    # Preserve the staged payload bytes exactly. The stock 14+10/30 source has
    # a different staging name and is deliberately not remounted over itself.
    for rel, data in desired.items():
        path = MODULE / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
    return {rel: sha(data) for rel, data in desired.items()}


def profiles(stock, payload):
    root = MODULE / 'profiles'
    root.mkdir(exist_ok=True)
    listing = ['stock ready', 'restore ready']
    names = []

    def profile(name, wide_mode=None, bw=4, exp=None, v84_60=False):
        daily = name == 'daily-v84'
        if daily:
            provider = 'provider.so'
        elif v84_60:
            provider = 'v84/provider_v84_6mode_isz_60fps.so'
        else:
            provider = 'v84/provider_v84_6mode_isz.so'
        wide = 'sensor.so' if daily else 'sensors/semco-wide-i/wide_i_v84_adrc16_6mode_isz.so'
        shader, parameters = 'fusion.spv', 'parameters.bin'
        if exp:
            bits, fps = exp
            provider, shader = 'exp/provider_exp.so', 'exp/linear16_multi.spv'
            parameters = f'exp/parameters_14_{bits}.bin'
        bindings = {'wide': wide, 'ndk': 'ndk.so'}
        if not daily:
            effective_wide = wide_mode or 'wide_i_stock_14_10_30.bin'
            source = f'modes/semco-wide-i/{effective_wide}'
            experimental = f'exp/{effective_wide}'
            if f'payload/{source}' not in payload and f'payload/{experimental}' in payload:
                source = experimental
            bindings['wide-mode'] = source
            bindings.update({'tele-mode': 'modes/semco-tele-i/tele_i_m24_dt45_fix.bin',
                             'ultra-mode': 'modes/ofilm-ultra-i/ultra_i_all_res.bin',
                             'front-mode': 'modes/sunny-front-i/front_i_m03_4x3_raw14_24fps.bin',
                             'front': 'sensors/sunny-front-i/front_i_m03_fll3905.so',
                             'chi': 'chi/com.qti.chi.override.isz.so',
                             'core': 'core/camera.qcom.core.highres_hfr.so',
                             'camx': f'camx/camxoverridesettings_raw55_bw{bw}.txt'})
        bindings['provider'] = provider
        files = {'parameters.bin': parameters, 'fusion.spv': shader,
                 'observed-routing-160.bin': 'observed-routing-160.bin',
                 'hdr-full-port.cl': 'hdr-full-port.cl', 'hdr-full-enable': '@sensor'}
        if exp:
            files.update({'linear16_multi.spv': shader, 'exp-fps': f'@{fps}', 'sensor-control': '@1'})
        needed = {f'payload/{src}' for src in (*bindings.values(), *files.values()) if not src.startswith('@')}
        missing = sorted(needed - payload.keys())
        if missing:
            raise ValueError(f'{name} lacks required files: {", ".join(missing)}')
        listing.append(f'{name} ready')
        names.append(name)
        rows = []
        for key, source in bindings.items():
            target = TARGETS[key]
            rel = f'payload/{source}'
            rows.append(f'bind {target} {rel} {payload.get(rel, "-")} {stock[target]}\n')
        for target, source in files.items():
            rel = source if source.startswith('@') else f'payload/{source}'
            rows.append(f'file {target} {rel} {payload.get(rel, "-")} -\n')
        write_text(root / f'{name}.plan', ''.join(rows))

    profile('all-lens-v84', 'wide_i_14_10_60.bin', v84_60=True)
    profile('v84-opengate-60', 'wide_i_14_10_60.bin', v84_60=True)
    profile('daily-v84')
    for fps in (30, 60):
        for bits, bw in ((10, 4), (12, 5), (14, 6)):
            mode = None if (bits, fps) == (10, 30) else f'wide_i_14_{bits}_{fps}.bin'
            profile(f'exp-{bits}-{fps}', mode, bw, (bits, fps))
    for fps in (24, 30):
        profile(f'exp-8k-dag-{fps}', f'wide_i_m31_8k_dag_{fps}fps.bin')
    for fps in (15, 20):
        profile(f'exp-50mp-dag-{fps}', f'wide_i_m00_50mp_dag_{fps}fps.bin')
    if len(names) != 13 or len(set(names)) != 13:
        raise ValueError('Release requires 13 distinct ready profiles')
    write_text(root / 'index', '\n'.join(listing) + '\n')
    return names


def shell_check(paths):
    scripts = 0
    for path in paths:
        if path.suffix not in TEXT_SUFFIXES and path.name not in TEXT_NAMES:
            continue
        data = path.read_bytes()
        if b'\r' in data or data.startswith(b'\xef\xbb\xbf'):
            raise ValueError(f'{path} requires UTF-8 without BOM and LF line endings')
        data.decode('utf-8')
        if path.suffix != '.sh':
            continue
        command = ['wsl.exe', '--exec', 'sh', '-n'] if os.name == 'nt' else ['sh', '-n']
        checked = subprocess.run(command, input=data, capture_output=True)
        if checked.returncode:
            raise ValueError(f'{path}: sh -n failed: {checked.stderr!r}')
        scripts += 1
    print(f'sh -n passed for all {scripts} scripts')


def write_manifest(name, entries):
    manifest = ''.join(f'{sha(data)}  {rel}\n' for rel, data in sorted(entries.items()))
    write_text(MODULE / name, manifest)
    return manifest.encode('utf-8')


def build(output):
    pins = release_pins()
    with ZipFile(ORIGINAL) as original:
        stock = baseline(original)
        payload = collect(original, pins)
        names = profiles(stock, payload)
        write_text(MODULE / 'profiles/java-packages-v84.txt', original.read('java-packages.txt').decode().replace('\r\n', '\n'))
        paths = {MODULE / name for name in original.namelist() if not name.endswith('/') and not name.startswith('payload/')}
    variant_path = MODULE / 'variant.json'
    variant = json.loads(variant_path.read_text(encoding='utf-8'))
    variant.update(variant='v85-all-in-one-lofic-alllens-isz', version_code=485,
                   source_baseline='offline84-cl-vk-preview15', default_profile='exp-12-60',
                   provider_build_identity='v84-6mode-isz',
                   provider_sha256=payload['payload/v84/provider_v84_6mode_isz.so'],
                   profiles=names, device_tested=True, phone_operations=[])
    write_text(variant_path, json.dumps(variant, ensure_ascii=False, indent=2) + '\n')
    paths.update(MODULE / rel for rel in payload)
    paths.update(MODULE / 'profiles' / f'{name}.plan' for name in names)
    paths.update((MODULE / 'profiles/index', MODULE / 'profiles/java-packages-v84.txt'))
    paths.add(MODULE / 'profile-transaction.sh')
    write_text(MODULE / 'payload.sha256', ''.join(f'{d}  {p}\n' for p, d in sorted(payload.items())))
    paths.discard(MODULE / 'installation.sha256')
    paths.discard(MODULE / 'bundle.sha256')
    shell_check(sorted(paths))
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Invalid release file: {path}')
    entries = {p.relative_to(MODULE).as_posix(): p.read_bytes() for p in paths}
    verify_release_payload({rel: data for rel, data in entries.items()
                            if rel.startswith('payload/') or rel.endswith('.apk')}, pins)
    install_only = {'customize.sh', 'README.md'}
    runtime = {rel: data for rel, data in entries.items() if rel not in install_only}
    entries['installation.sha256'] = write_manifest('installation.sha256', runtime)
    entries['bundle.sha256'] = write_manifest('bundle.sha256', entries)

    # Build and verify inside the authorized tools directory before publication.
    with tempfile.TemporaryDirectory(prefix='.package-v85-', dir=WORK / 'tools') as temp:
        candidate = Path(temp) / ARCHIVE
        with ZipFile(candidate, 'w', compression=ZIP_DEFLATED, compresslevel=9) as archive:
            for rel, data in sorted(entries.items()):
                info = ZipInfo(rel)
                info.create_system = 3
                executable = rel.endswith('.sh') or rel in ('payload/enumerate', 'payload/x17ctl')
                info.external_attr = (0o100755 if executable else 0o100644) << 16
                archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(candidate) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != entries.keys():
                raise ValueError('ZIP CRC or file list verification failed')
            for manifest in ('bundle.sha256', 'installation.sha256', 'payload.sha256'):
                for line in archive.read(manifest).decode().splitlines():
                    expected, rel = line.split('  ', 1)
                    if sha(archive.read(rel)) != expected:
                        raise ValueError(f'{manifest} verification failed for {rel}')
        os.replace(candidate, output)
    print(f'{output}\nSHA-256 {sha(output.read_bytes())}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-only', action='store_true', help='accepted for compatibility; output is always under tools')
    args = parser.parse_args()
    try:
        build(WORK / 'tools' / ARCHIVE)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Packaging failed: {error}\n')
