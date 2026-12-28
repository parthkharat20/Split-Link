#!/usr/bin/env bash
# Ubuntu x86_64. Install only into a new directory owned by the current runner.
set -euo pipefail
dest="${1:?provide a new absolute installation directory}"
[[ "$dest" == /* && ! -e "$dest" && "$(uname -m)" == x86_64 ]]
mkdir -p "$dest"
cd "$dest"
curl --retry 3 -fsSL https://github.com/tamarin-prover/tamarin-prover/releases/download/1.12.0/tamarin-prover-1.12.0-linux64-ubuntu.tar.gz -o prover.tgz
curl --retry 3 -fsSL https://github.com/maude-lang/Maude/releases/download/Maude3.5.1/Maude-3.5.1-linux-x86_64.zip -o maude.zip
sha256sum -c <<'SUMS'
201be06f469e47cff554df6ca93db8366fc2c69d70c61fcbd1370a1074b469c6  prover.tgz
72ed1ca87e3b3d0dfc6ee1436baf154bf04c45ff97d521bec040c5e8dfc8f92c  maude.zip
SUMS
tar xzf prover.tgz
unzip -q maude.zip
for name in maude tamarin-prover; do
  bin="$(find "$dest" -type f -name "$name" -print -quit)"
  test -n "$bin"
  chmod u+x "$bin"
  dirname "$bin" >> paths
done
export PATH="$(paste -sd: paths):$PATH"
maude --version
tamarin-prover --version
