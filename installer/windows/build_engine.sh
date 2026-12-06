#!/bin/bash
# Build the WSL engine: a minimal Ubuntu root filesystem with Augur and its tools in /opt/augur.
# Usage: bash installer/windows/build_engine.sh <output.tar.gz>     (needs Docker)
set -euo pipefail
OUT="$(realpath -m "${1:-dist/augur-engine.tar.gz}")"
mkdir -p "$(dirname "$OUT")"
NAME="augur-engine-build-$$"
docker run --name "$NAME" ubuntu:24.04 bash -euo pipefail -c '
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends ca-certificates curl bzip2 >/dev/null
  curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C /usr/local bin/micromamba
  micromamba create -y -q -p /opt/augur -c conda-forge -c bioconda \
      python=3.11 augur mafft iqtree fasttree seqkit
  micromamba clean -y -a -q
  apt-get purge -y -qq curl bzip2 >/dev/null; apt-get autoremove -y -qq >/dev/null
  rm -rf /var/lib/apt/lists/* /root/.cache /tmp/*
  printf "[automount]\noptions = \"metadata\"\n[interop]\nappendWindowsPath = false\n" > /etc/wsl.conf
  /opt/augur/bin/augur --version
'
docker export "$NAME" | gzip -6 > "$OUT"
docker rm "$NAME" >/dev/null
ls -la "$OUT"
