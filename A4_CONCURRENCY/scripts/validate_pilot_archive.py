"""Audit the original pilot against its own preserved version-1 source snapshot."""
import hashlib,json,subprocess,sys,tempfile,zipfile
from pathlib import Path
P=Path(__file__).resolve().parents[1]
NAME='a4-pilot-20261208-175109-443784.zip'
def main():
    archive=P/'data/raw'/NAME;known=json.loads((P/'data/raw/archive_sha256.json').read_text())
    h=hashlib.sha256(archive.read_bytes()).hexdigest()
    if h!=known[NAME]:raise RuntimeError('Original pilot ZIP hash mismatch')
    with tempfile.TemporaryDirectory(prefix='a4-pilot-v1-') as tmp:
        root=Path(tmp)
        with zipfile.ZipFile(archive) as z:
            if len(z.namelist())!=len(set(z.namelist())):raise RuntimeError('Duplicate ZIP entries')
            for i in z.infolist():
                if not (root/i.filename).resolve().is_relative_to(root) or (i.external_attr>>16)&0o170000==0o120000:raise RuntimeError('Unsafe ZIP member')
            z.extractall(root)
        raw=root/archive.stem
        script='import json,sys;from validate_a4 import validate;print(json.dumps(validate(sys.argv[1],write=False)[0]))'
        r=subprocess.run([sys.executable,'-B','-c',script,str(raw)],cwd=raw/'source_snapshot/scripts',capture_output=True,text=True,timeout=180)
        if r.returncode or r.stderr:raise RuntimeError('Archived pilot audit failed:\n'+r.stderr)
        result=json.loads(r.stdout);result.update(archive_sha256=h,source_version='Original pilot snapshot; not coordinator revision 2')
        print(json.dumps(result,indent=2))
if __name__=='__main__':main()
