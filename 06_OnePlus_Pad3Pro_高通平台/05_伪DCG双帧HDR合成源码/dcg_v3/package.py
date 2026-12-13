"""Package the local development build. This is not a camera acceptance test."""
import hashlib, pathlib, shutil, zipfile
root = pathlib.Path(__file__).resolve().parent
module = root / 'module'
payload = module / 'system/vendor/lib64'
payload.mkdir(parents=True, exist_ok=True)
donor = root.parent / 'camx.provider-impl.so'
expected = 'a2de3f8a53c52139e3d2d0d6f089de1deddfcdc371a570568a7d7c942289572f'
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
if digest(donor) != expected: raise SystemExit('Donor mismatch')
provider = root / 'build/camx.provider-impl.so'
if b'/vendor/lib64/camera/com.qti.sensor.imx363.so' in provider.read_bytes():
    raise SystemExit('Refusing to package staging provider; run build.ps1 without -Staging')
if b'/vendor/lib64/libdcg_provider_real.so' not in provider.read_bytes():
    raise SystemExit('Production donor path missing')
shutil.copyfile(donor, payload / 'libdcg_provider_real.so')
shutil.copyfile(provider, payload / 'camx.provider-impl.so')
paths = [payload / 'camx.provider-impl.so', payload / 'libdcg_provider_real.so']
(module / 'payload.sha256').write_bytes(''.join(f'{digest(p)}  {p.relative_to(module).as_posix()}\n' for p in paths).encode('utf-8'))
out = root / 'Simulated_DCG_KSU_3.0.0_DEV_UNVERIFIED.zip'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for p in sorted(module.rglob('*')):
        if not p.is_file(): continue
        name = p.relative_to(module).as_posix()
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = ((0o100755 if p.suffix == '.sh' else 0o100644) << 16)
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, p.read_bytes())
print(f'{out}\nSHA256 {digest(out)}\nDevelopment package: real camera acquisition/fusion is NOT validated.')
