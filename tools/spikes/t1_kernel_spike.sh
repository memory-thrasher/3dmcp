#!/usr/bin/env bash
# T1 kernel spike — pinned build123d + cadquery-ocp-novtk on Python 3.14 (plan D1)
# Verdict: PASS → T2 unblocked. FAIL → escalate to Sid with fallback options.
set -uo pipefail
cd /home/sid/projects/3dmcp || exit 1
VENV=/home/sid/projects/3dmcp/.venv/bin
# Host /tmp is a 64M tmpfs, and pip streams downloads through tempfile in TMPDIR
# (default /tmp) REGARDLESS of --cache-dir — both must live on the main disk.
# (2026-12-18 ENOSPC x2: attempt 1 cache-in-/tmp, attempt 2 cache-on-disk-but-TMPDIR-default)
export TMPDIR=/home/sid/projects/3dmcp/.pi/tmp
mkdir -p "$TMPDIR"
CACHE="$TMPDIR/pipcache-t1"
trap 'rm -rf "$CACHE"' EXIT

echo "=== pre-install disk ==="
df -h /home/sid/projects | tail -1

echo "=== install: build123d==0.14.0 cadquery-ocp-novtk==8.0.1.1.0 ==="
"$VENV/pip" install --cache-dir "$CACHE" build123d==0.14.0 cadquery-ocp-novtk==8.0.1.1.0
rc=$?
echo "pip exit code: $rc"
if [ $rc -ne 0 ]; then
  echo "SPIKE FAIL: install step"
  echo "=== failure diagnostics: /tmp + TMPDIR state ==="
  df -h /tmp
  du -sh "$TMPDIR" 2>/dev/null || true
  ls -laS "$TMPDIR" 2>/dev/null | head -8
  exit 1
fi

echo "=== import + box->STL + trimesh check ==="
"$VENV/python" - <<'EOF'
import time
t0 = time.time()
import build123d
print("build123d version:", build123d.__version__, f"(import {time.time()-t0:.1f}s)")
from build123d import Box, BuildPart
with BuildPart() as bp:
    Box(10, 10, 10)
part = bp.part
try:
    part.export_stl("/tmp/t1_box.stl")
except Exception:
    from build123d import export_stl
    export_stl(part, "/tmp/t1_box.stl")
import trimesh
m = trimesh.load("/tmp/t1_box.stl")
print("watertight:", m.is_watertight, "| volume:", round(float(m.volume), 3), "| faces:", len(m.faces))
assert m.is_watertight, "box STL not watertight"
assert abs(m.volume - 1000.0) < 1.0, f"unexpected volume {m.volume}"
print("SPIKE PASS: kernel installable, importable, exports watertight solids")
EOF
rc=$?

echo "=== post-install disk ==="
df -h /home/sid/projects | tail -1
exit $rc