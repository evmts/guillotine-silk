#!/usr/bin/env bash
# Inside scripts/cf_run.sh only. Rebuild the native bundle when R2 is cold.
set -euo pipefail
[[ $(uname -s) == Linux && -d /work && -n ${DEPS_URL:-} ]] || {
  echo 'Run via scripts/cf_run.sh inside Cloudflare.' >&2
  exit 1
}

unset DEPS_URL EEST_URL GUIL_URL W45_URL
prefix=/opt/evm-deps
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$prefix"/{lib,include}
cd "$tmp"

fetch() {
  local name=$1 repo=$2 rev=$3 checksum=$4
  mkdir "$name"
  curl -fsSL --retry 3 "https://codeload.github.com/$repo/tar.gz/$rev" -o "$name.tar.gz"
  echo "$checksum  $name.tar.gz" | sha256sum -c -
  tar -xzf "$name.tar.gz" --strip-components=1 -C "$name"
}

build_mcl() {
  fetch mcl herumi/mcl e67f9e6eab43116a14751bf7166c59d98728297a \
    4beebf1d0c127f9d7f44eac57bf04ec6edc8cb940db9d99c8dfb9444de89fc74
  # GCC 12 emits extensive AVX intrinsic warnings. Keep the last diagnostics on failure.
  make -s -C mcl -j2 lib/libmcl.a MCL_FP_BIT=384 MCL_FR_BIT=256 >mcl.log 2>&1 || {
    tail -100 mcl.log >&2
    exit 1
  }
  cp mcl/lib/libmcl.a "$prefix/lib/"
  cp -R mcl/include/{mcl,cybozu} "$prefix/include/"
}

build_kzg() {
  # c-kzg v2.1.5 and its exact blst submodule.
  fetch ckzg ethereum/c-kzg-4844 7043f4d4dd7cedf510294d1336a24522c423d09d \
    f3770ae12cb5abe5991b4c09d25ae28a01b1c4f575d3107075e2970c99b7971b
  fetch blst supranational/blst 6d960cd05d6fe2b5bc9ba161edf0c1a131b87c4c \
    ddf13e55b004aa3a353234983b85968279f9faf0f9d0c59302bd4c1e39a2d5e7
  (cd blst && ./build.sh -D__BLST_PORTABLE__)
  cp blst/libblst.a "$prefix/lib/"
  cp blst/bindings/{blst,blst_aux}.h "$prefix/include/"

  cc -O3 -fPIC -Ickzg/src -Iblst/bindings -c ckzg/src/ckzg.c -o ckzg.o
  ar rcs "$prefix/lib/libckzg.a" ckzg.o
  cp ckzg/src/trusted_setup.txt "$prefix/"
}

build_secp_json() {
  fetch secp bitcoin-core/secp256k1 0cdc758a56360bf58a851fe91085a327ec97685a \
    385c115a21ee1ff31d0b0320acc2b278c92f7bde971f510566ad481a38835be0
  cc -O3 -fPIC -DENABLE_MODULE_RECOVERY=1 -Isecp -Isecp/src -Isecp/include \
    -c secp/src/{secp256k1,precomputed_ecmult,precomputed_ecmult_gen}.c
  ar rcs "$prefix/lib/libsecp256k1.a" secp256k1.o precomputed_ecmult{,_gen}.o
  cp secp/include/*.h "$prefix/include/"

  fetch yyjson ibireme/yyjson 8b4a38dc994a110abaec8a400615567bd996105f \
    94e9c90f8f12d8329f2c0756782d21e5c278729023cd2c5fe47e323a35947ed6
  cc -O3 -fPIC -c yyjson/src/yyjson.c -o yyjson.o
  ar rcs "$prefix/lib/libyyjson.a" yyjson.o
  cp yyjson/src/yyjson.h "$prefix/include/"
}

# Two make jobs plus one compiler per other group fit the four-vCPU container.
build_mcl & mcl_pid=$!
build_kzg & kzg_pid=$!
build_secp_json & secp_pid=$!
status=0
for pid in "$mcl_pid" "$kzg_pid" "$secp_pid"; do
  wait "$pid" || status=1
done
exit "$status"
