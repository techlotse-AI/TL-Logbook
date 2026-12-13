"""Compare inventory from the running image with both Trivy outputs."""
import ctypes
import json
import os
import re
import sys
import sysconfig
from email.parser import Parser
from importlib.metadata import distributions
from pathlib import Path


def python_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


report, sbom = (json.loads(Path(arg).read_text()) for arg in sys.argv[1:])
assert report["Metadata"]["OS"]["Family"] == "debian"
assert report["Metadata"]["OS"]["Name"].split(".")[0] == "13"
assert os.getuid() == os.getgid() == 10001
for extension in Path(sysconfig.get_config_var("DESTSHARED")).glob("*.so"):
    ctypes.PyDLL(str(extension))

# Distroless keeps one Debian control record per installed binary package.
debs = set()
for path in Path("/var/lib/dpkg/status.d").iterdir():
    if not path.name.endswith(".md5sums"):
        record = Parser().parsestr(path.read_text())
        debs.add(record["Package"])
wheels = {(python_name(d.metadata["Name"]), d.version) for d in distributions()}
assert {"libc6", "libstdc++6", "libbz2-1.0", "libffi8", "liblzma5"} <= debs
assert {"pymupdf", "pdfplumber", "fastapi", "uvicorn"} <= {name for name, _ in wheels}

scanned = {r["Type"]: r["Packages"] for r in report["Results"]}
components = sbom["components"]
for deb_names, python_versions in [
    ({p["Name"] for p in scanned["debian"]},
     {(python_name(p["Name"]), p["Version"]) for p in scanned["python-pkg"]}),
    ({c["name"] for c in components if c.get("purl", "").startswith("pkg:deb/debian/")},
     {(python_name(c["name"]), c["version"]) for c in components
      if c.get("purl", "").startswith("pkg:pypi/")}),
]:
    assert debs <= deb_names, sorted(debs - deb_names)
    assert wheels <= python_versions, sorted(wheels - python_versions)
print(f"CPython {sys.version.split()[0]}, {len(debs)} Debian packages, {len(wheels)} Python distributions verified")
