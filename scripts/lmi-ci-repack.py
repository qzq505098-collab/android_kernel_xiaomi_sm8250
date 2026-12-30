#!/usr/bin/env python3
"""Repack a verified board-release template for an untested CI kernel.
Never writes a physical device or publishes a release.
"""
from pathlib import Path
from zipfile import ZipFile
import argparse, hashlib, json, re, stat
TEMPLATE_SHA = 'a88e3eb4f35132c5b8c9375a6f04d237b812ce78592b6d1f1b8a536cb077d121'
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('template','image','dtb','dtbo','config','output'): p.add_argument(name,type=Path)
    p.add_argument('source_commit')
    p.add_argument('--upstream-kernel', required=True)
    p.add_argument('--finasu-commit', required=True)
    p.add_argument('--susfs-commit', required=True)
    p.add_argument('--baseline-boot-sha')
    p.add_argument('--baseline-dtbo-sha')
    a=p.parse_args()
    for commit in (a.source_commit, a.upstream_kernel, a.finasu_commit, a.susfs_commit):
        if not re.fullmatch(r'[0-9a-f]{40}',commit): raise SystemExit('Invalid source commit')
    if bool(a.baseline_boot_sha) != bool(a.baseline_dtbo_sha): raise SystemExit('Both baseline hashes required together')
    if a.baseline_boot_sha and not all(re.fullmatch(r'[0-9a-f]{64}', h) for h in (a.baseline_boot_sha, a.baseline_dtbo_sha)): raise SystemExit('Invalid exact baseline hash')
    if a.output.exists(): raise SystemExit('Refusing to overwrite output')
    if sha(a.template.read_bytes())!=TEMPLATE_SHA: raise SystemExit('Unverified original template')
    image=a.image.read_bytes()
    dtb=a.dtb.read_bytes();dtbo=a.dtbo.read_bytes()
    if len(image)<64 or image[56:60]!=b'ARMd': raise SystemExit('Invalid arm64 Image')
    cfg=a.config.read_bytes()
    import gzip
    i=image.index(b'IKCFG_ST')+8;j=image.index(b'IKCFG_ED',i)
    if gzip.decompress(image[i:j])!=cfg: raise SystemExit('Kernel/config mismatch')
    with ZipFile(a.template) as zin:
        if zin.testzip() or len(set(zin.namelist()))!=len(zin.namelist()): raise SystemExit('Bad release template ZIP')
        m=json.loads(zin.read('lmi-build.json'))
        if sha(zin.read('kernels/miui/Image'))!=m['kernel_sha256']: raise SystemExit('Invalid template kernel')
        if sha(dtb)!=m['dtb_sha256'] or dtb!=zin.read('kernels/miui/dtb'): raise SystemExit('DTB differs from verified board build')
        if sha(dtbo)!=m['dtbo_sha256'] or dtbo!=zin.read('kernels/miui/dtbo.img'): raise SystemExit('DTBO differs from verified board build')
        script=zin.read('anykernel.sh');old=m['kernel_sha256'].encode()
        if script.count(old)!=1: raise SystemExit('Unexpected installer kernel hash')
        script=script.replace(old,sha(image).encode(),1)
        if a.baseline_boot_sha:
            if a.baseline_dtbo_sha != m['dtbo_padded_partition_sha256']: raise SystemExit('New baseline DTBO not verified target')
            ob=m['required_boot_sha256'].encode(); od=m['required_dtbo_baseline_sha256'].encode()
            if script.count(ob)!=1 or script.count(od)!=1: raise SystemExit('Unexpected exact installer baseline')
            script=script.replace(ob,a.baseline_boot_sha.encode(),1).replace(od,a.baseline_dtbo_sha.encode(),1)
            m.update(required_boot_sha256=a.baseline_boot_sha,required_dtbo_baseline_sha256=a.baseline_dtbo_sha)
        script=re.sub(rb'FinaSU [0-9a-f]{8}',b'FinaSU '+a.finasu_commit[:8].encode(),script,count=1)
        script=script.replace(b'touch-FOD and board compatibility fix',b'touch-FOD and board compatibility fix (CI unverified)',1)
        m.update(source_commit=a.source_commit,upstream_kernel=a.upstream_kernel,finasu_commit=a.finasu_commit,susfs_commit=a.susfs_commit,kernel_sha256=sha(image),device_tested=False,diagnostic_only=True,ci_unverified=True,template_zip_sha256=TEMPLATE_SHA,independent_path_hide_legacy=False)
        replacement={'kernels/miui/Image':image,'lmi-build.json':(json.dumps(m,indent=2)+'\n').encode(),'anykernel.sh':script}
        a.output.parent.mkdir(parents=True,exist_ok=True)
        with ZipFile(a.output,'x') as zout:
            for z in zin.infolist():
                data=replacement.get(z.filename, None)
                if data is None: data=zin.read(z)
                zout.writestr(z,data)
        with ZipFile(a.output) as z:
            if z.testzip() or sha(z.read('kernels/miui/Image'))!=m['kernel_sha256']: raise SystemExit('Output verification failed')
            if (z.read('kernels/miui/dtb')!=dtb or z.read('kernels/miui/dtbo.img')!=dtbo or
                z.read('anykernel.sh')!=script): raise SystemExit('Output payload mismatch')
    print(sha(a.output.read_bytes()),a.output.name)
if __name__=='__main__': main()
