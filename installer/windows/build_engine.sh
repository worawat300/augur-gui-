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
      python=3.11 augur mafft iqtree fasttree seqkit epa-ng gappa usher ucsc-fatovcf
  micromamba clean -y -a -q
  # SmartPhylo Build calls IQ-TREE as "iqtree": link it to whichever name this IQ-TREE version installs
  if [ ! -e /opt/augur/bin/iqtree ]; then
    for n in iqtree3 iqtree2; do [ -e /opt/augur/bin/$n ] && ln -s $n /opt/augur/bin/iqtree && break; done
  fi
  for t in iqtree mafft epa-ng gappa usher faToVcf; do command -v /opt/augur/bin/$t >/dev/null || { echo "missing $t"; exit 1; }; done
  apt-get purge -y -qq curl bzip2 >/dev/null; apt-get autoremove -y -qq >/dev/null
  rm -rf /var/lib/apt/lists/* /root/.cache /tmp/*
  printf "[automount]\noptions = \"metadata\"\n[interop]\nappendWindowsPath = false\n" > /etc/wsl.conf
  /opt/augur/bin/augur --version
'
docker export "$NAME" | gzip -6 > "$OUT"
docker rm "$NAME" >/dev/null
ls -la "$OUT"
