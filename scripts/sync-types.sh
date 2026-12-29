#!/usr/bin/env bash
# Regenerate magisterial/types.py from the published OpenAPI contract.
#
# By default pulls the live spec; pass a path to use a local artifact
# (e.g. ../magisterial/api/public_api/openapi.json during development).
#
#   ./scripts/sync-types.sh [spec-path-or-url]
#
# Requires: pip install datamodel-code-generator
set -euo pipefail
cd "$(dirname "$0")/.."

SPEC="${1:-https://api.magisterial.ai/v1/openapi.json}"

if [[ "$SPEC" == http* ]]; then
  curl -fsS "$SPEC" -o openapi.json
else
  cp "$SPEC" openapi.json
fi

datamodel-codegen \
  --input openapi.json \
  --input-file-type openapi \
  --output magisterial/types.py \
  --output-model-type pydantic_v2.BaseModel \
  --target-python-version 3.10 \
  --use-schema-description \
  --disable-timestamp \
  --use-double-quotes \
  --collapse-root-models

# Timestamps are UtcDatetime (magisterial/_datetime.py): one the API sends
# without an offset is read as UTC instead of failing the whole response.
python - <<'PY'
import re
from pathlib import Path

path = Path("magisterial/types.py")
source = path.read_text()
source, dropped = re.subn(r"^    AwareDatetime,\n", "", source, flags=re.M)
source, added = re.subn(
    r"^from pydantic import \(\n.*?^\)\n",
    lambda m: m.group(0) + "\nfrom ._datetime import UtcDatetime\n",
    source,
    count=1,
    flags=re.M | re.S,
)
assert dropped == 1 and added == 1, "the generated pydantic import changed; update this step"
path.write_text(re.sub(r"\bAwareDatetime\b", "UtcDatetime", source))
PY

echo "Regenerated magisterial/types.py from $SPEC"
echo "Review the diff, run pytest, and bump the version if shapes changed."
