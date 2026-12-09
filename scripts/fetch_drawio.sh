# Download the pinned, self-hosted draw.io web app into web/public/drawio (gitignored).
#
#   bash scripts/fetch_drawio.sh          # install the pinned version (no-op if present)
#   FORCE=1 bash scripts/fetch_drawio.sh  # reinstall
#
# The wiki never loads anything from diagrams.net: the viewer and the embedded editor
# are served from /drawio/. To upgrade, change DRAWIO_VERSION and DRAWIO_SHA256
# (sha256 of draw.war from https://github.com/jgraph/drawio/releases), then re-run.
# Works in Git Bash on Windows, macOS and Linux: needs curl and Python 3, not unzip.
set -euo pipefail

DRAWIO_VERSION="v32.8.3"
DRAWIO_SHA256="2aaaa5f736f2db4ab25c24ded49869d00a631856bc7f54bb23a22478fbf65470"
URL="https://github.com/jgraph/drawio/releases/download/${DRAWIO_VERSION}/draw.war"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${ROOT}/web/public/drawio"
MARKER="${DEST}/.wiki-drawio-version"

if [[ -z "${FORCE:-}" && -f "${MARKER}" && "$(cat "${MARKER}")" == "${DRAWIO_VERSION}" ]]; then
  echo "draw.io ${DRAWIO_VERSION} already installed in web/public/drawio"
  exit 0
fi

# Find a working Python 3.9+ (on Windows `python3` may be a Store stub that does nothing).
PYTHON=""
for candidate in python3 python py; do
  if command -v "${candidate}" >/dev/null 2>&1 &&
    "${candidate}" -c 'import sys; sys.exit(sys.version_info < (3, 9))' >/dev/null 2>&1; then
    PYTHON="${candidate}"
    break
  fi
done
if [[ -z "${PYTHON}" ]]; then
  echo "error: Python 3.9+ is required to unpack draw.io (or run: uv run bash scripts/fetch_drawio.sh)" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "${TMP}"' EXIT
WAR="${TMP}/draw.war"

echo "Downloading draw.io ${DRAWIO_VERSION}…"
curl --fail --location --silent --show-error --retry 3 --output "${WAR}" "${URL}"

# Verify the checksum, then extract with path-traversal checks. The war file is a zip
# of src/main/webapp; WEB-INF and META-INF (servlet config) and source maps are not needed.
"${PYTHON}" -I - "${WAR}" "${DEST}" "${DRAWIO_SHA256}" "${DRAWIO_VERSION}" <<'PY'
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

war, dest, expected, version = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
digest = hashlib.sha256(war.read_bytes()).hexdigest()
if digest != expected:
    sys.exit(f"error: checksum mismatch for draw.war\n  expected {expected}\n  got      {digest}")

staging = dest.with_name(dest.name + ".tmp")
shutil.rmtree(staging, ignore_errors=True)
staging.mkdir(parents=True)
root = staging.resolve()
count = 0
with zipfile.ZipFile(war) as archive:
    for info in archive.infolist():
        name = info.filename
        if name.startswith(("WEB-INF/", "META-INF/")) or name.endswith(("/", ".map")):
            continue
        target = (staging / name).resolve()
        if not target.is_relative_to(root):
            sys.exit(f"error: unsafe path in archive: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
        count += 1
for required in ("index.html", "js/viewer-static.min.js"):
    if not (staging / required).is_file():
        sys.exit(f"error: {required} missing from draw.war")
(staging / ".wiki-drawio-version").write_text(version)
shutil.rmtree(dest, ignore_errors=True)
staging.rename(dest)
print(f"Installed draw.io {version} ({count} files) into {dest}")
PY
