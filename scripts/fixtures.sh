#!/usr/bin/env bash
# Cloudflare-only recovery for missing EEST/benchmark bundles.
set -euo pipefail
[[ $(uname -s) == Linux && -d /work && -n ${DEPS_URL:-} ]] || {
  echo 'Run via scripts/cf_run.sh inside Cloudflare.' >&2
  exit 1
}

unset DEPS_URL EEST_URL GUIL_URL W45_URL
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
download() {
  curl -fsSL --retry 3 "$1" -o "$2"
  echo "$3  $2" | sha256sum -c -
}

case ${1:-} in
  eest)
    # Match evmts/guillotine scripts/fetch-eest-fixtures.sh and its state-test baseline.
    download https://github.com/ethereum/execution-specs/releases/download/tests@v21.0.3/fixtures.tar.gz \
      fixtures.tar.gz 46bd48fb71a23da084218fe856fe442ab0c8d00c85c1c1aead0d2a965804fd24
    mkdir -p /tmp/eest
    tar -xzf fixtures.tar.gz -C /tmp/eest --no-anchored 'fixtures/state_tests'
    count=$(find /tmp/eest/fixtures/state_tests -type f -name '*.json' | wc -l)
    echo "EEST state-test files: $count"
    [[ $count == 10693 ]]
    ;;
  bench)
    # Build the comparison runner and use its matching inputs from a single revision.
    rev=b3ceefa75f953820689e2cd2aa8bbbe917d2c387
    download "https://codeload.github.com/evmts/guillotine/tar.gz/$rev" \
      guillotine.tar.gz d15ea444d663e6ff6d12b55c2e96388623851306898a171d6a6664b4bb9f98ce
    # Prefer the official community mirror list's first entry to avoid origin throttling.
    archive=zig-x86_64-linux-0.17.1.tar.xz
    curl -fsSL --max-time 60 "https://pkg.hexops.org/zig/$archive" -o zig.tar.xz ||
      curl -fsSL --retry 2 --max-time 300 "https://ziglang.org/download/0.17.1/$archive" -o zig.tar.xz
    echo "3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a  zig.tar.xz" | sha256sum -c -
    mkdir zig guillotine home
    tar -xf zig.tar.xz --strip-components=1 -C zig
    tar -xf guillotine.tar.gz --strip-components=1 -C guillotine
    # The Zig runner links Guillotine's Rust bn254_wrapper. Debian 12's cargo
    # predates its v4 lockfile. Use just rustc, cargo and the matching stdlib.
    dist=https://static.rust-lang.org/dist/2026-12-24
    target=1.101.0-x86_64-unknown-linux-gnu
    for component in cargo rustc rust-std; do
      case "$component" in
        cargo) digest=3e345d27736d3fd84da125f6d9023c493bceaa3a8a6d5007cb3988a28fbca20e ;;
        rustc) digest=e4b015cbd2cc8abd44ab79e97f813e9f6053069ef1cb3093829d2f25e1a6baed ;;
        rust-std) digest=6114df92459b012144a6cdefd7779549344a115cb145d55541a51cba7719b3b4 ;;
      esac
      download "$dist/$component-$target.tar.xz" "$component.tar.xz" "$digest"
      tar -xf "$component.tar.xz"
      "$component-$target/install.sh" --disable-ldconfig --prefix="$tmp/rust" >/dev/null
    done
    cd guillotine
    env -i HOME="$tmp/home" PATH="$tmp/zig:$tmp/rust/bin:$PATH" zig build bench-compare-build -Doptimize=ReleaseFast -j4
    mkdir -p /tmp/bins /tmp/workloads
    install -m755 zig-out/bin/guillotine-compare /tmp/bins/
    cp bench/compare/workloads/*.json /tmp/workloads/
    echo "$rev" > /tmp/bins/guillotine.sha
    [[ $(find /tmp/workloads -name '*.json' ! -name 'manifest.json' | wc -l) == 45 ]]
    ;;
  *) echo 'Expected eest or bench.' >&2; exit 2 ;;
esac
