import base64, glob, hashlib, io, json, os, shutil, tarfile
from pathlib import Path, PurePosixPath

def sha(data):
    return hashlib.sha256(data).hexdigest()

def unpack(data, dest):
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        for member in t.getmembers():
            p = PurePosixPath(member.name)
            if p.is_absolute() or ".." in p.parts or not (member.isfile() or member.isdir()):
                raise SystemExit("Invalid archive entry: " + member.name)
        t.extractall(dest, filter="data")

def inventory(root):
    root = Path(root)
    return {p.relative_to(root).as_posix(): sha(p.read_bytes())
            for p in sorted(root.rglob("*")) if p.is_file() and p.relative_to(root).as_posix() != ".nojekyll"}

def main():
    expected = Path("chunks/site.tar.gz.sha256").read_text().split()[0]
    encoded = b"".join(Path(p).read_bytes() for p in sorted(glob.glob("chunks/site.tar.gz.b64.*")))
    archive = base64.b64decode(encoded, validate=True)
    if sha(archive) != expected:
        raise SystemExit("Base archive checksum mismatch")
    m = json.loads(Path("delta/manifest.json").read_text())
    if m["base_sha256"] != expected:
        raise SystemExit("Delta was prepared for a different base archive")
    site = Path("_site")
    if site.exists():
        shutil.rmtree(site)
    site.mkdir()
    unpack(archive, site)
    parts = []
    for part in m["parts"]:
        p = PurePosixPath(part["path"])
        if p.is_absolute() or ".." in p.parts or len(p.parts) != 2 or p.parts[0] != "delta":
            raise SystemExit("Invalid delta part")
        data = Path(p).read_bytes()
        if sha(data) != part["sha256"]:
            raise SystemExit("Delta part checksum mismatch: " + str(p))
        parts.append(data)
    for rel in m["remove"]:
        p = PurePosixPath(rel)
        if p.is_absolute() or ".." in p.parts:
            raise SystemExit("Invalid removal path")
        (site / rel).unlink()
    unpack(base64.b64decode(b"".join(parts), validate=True), site)
    actual = inventory(site)
    if actual != m["files"]:
        raise SystemExit("Final site does not match expected files")
    (site / ".nojekyll").touch()
    print("Verified site files:", len(actual))

if __name__ == "__main__":
    main()
