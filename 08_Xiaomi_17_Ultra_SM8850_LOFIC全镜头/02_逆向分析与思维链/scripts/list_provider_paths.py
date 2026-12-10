import re
for name, p in [("v84", r"<x17u_workspace>/module_v85\payload\v84\provider_v84_6mode_isz_60fps.so"),
                ("exp", r"<x17u_workspace>/module_v85\payload\exp\provider_exp.so")]:
    raw = open(p, "rb").read()
    strs = sorted(set(m.decode("ascii") for m in re.findall(rb"/data/vendor/camera/x17-camera9[^\x00\"\'\s]*", raw)))
    print(f"=== {name} paths ===")
    for s in strs:
        print(" ", s)