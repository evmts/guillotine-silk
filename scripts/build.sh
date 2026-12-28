#!/usr/bin/env bash
# Run inside the Cloudflare container through scripts/cf_run.sh.
set -euo pipefail
mkdir -p build
# Link against the container's system libraries with Clang. Silk's bundled libc
# stubs cannot satisfy the versioned GLIBC references in libcrypto and libstdc++.
clang -shared -fPIC -O2 -Wl,-z,defs -Wno-deprecated-declarations \
  -I/opt/evm-deps/include native/host.c native/precompiles.c \
  /opt/evm-deps/lib/{libckzg,libblst,libsecp256k1,libmcl,libyyjson}.a \
  -lcrypto -lgmp -lstdc++ -lpthread -lm -o build/libguillotine.so
if [[ ${1:-} == test ]]; then
  clang -I/opt/evm-deps/include scripts/test_host.c native/host.c /opt/evm-deps/lib/libyyjson.a \
    -Wl,--wrap=ftw,--wrap=fork,--wrap=waitpid -lm -o build/test-host
  ./build/test-host
  silk -fsyntax-only src/main.silk
  silk test --backend=llvm -O2
fi
silk build --backend=llvm -O3
ln -f build/guillotine-silk build/guillotine-silk-eest
ln -f build/guillotine-silk build/guillotine-silk-bench
