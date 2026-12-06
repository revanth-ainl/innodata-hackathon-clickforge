#!/bin/bash
# Applies the reference implementation to the repository checkout in /app.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
