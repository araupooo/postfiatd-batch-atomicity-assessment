#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sha256sum -c evidence/SHA256SUMS
python3 harness/batch.py | tee evidence/harness.log
sha256sum report.md README.md harness/batch.py evidence/harness.log evidence/transcript.txt > evidence/SHA256SUMS
sha256sum -c evidence/SHA256SUMS
