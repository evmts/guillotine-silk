#!/usr/bin/env bash
# usage: build.sh BASE_CHECKOUT YYJSON_SRC OUT_DIR   (needs clang, python3, libssl headers)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=$1 json=$2 out=$3
flags=(-O3 -w -fwrapv -fno-strict-aliasing "-I$json")
mkdir -p "$out"
clang "${flags[@]}" -c "$base/native/host.c" -o "$out/host.o"
clang "${flags[@]}" -c "$json/yyjson.c" -o "$out/yyjson.o"
clang "${flags[@]}" -c "$here/precompiles_min.c" -o "$out/pre.o"
one() { # name, source path, root module, extra
  python3 -I "$here/silkc.py" "$out/$1.c" "$2" "$3" ${4:-}
  clang "${flags[@]}" "$out/$1.c" "$out/host.o" "$out/yyjson.o" "$out/pre.o" -lcrypto -o "$out/$1"
}
one original "$base/src" main
one original-tests "$base/src" tests --tests
python3 -I "$here/overlay.py" "$base/src" "$out/hooked"
one flight "$out/hooked:$here" flight_main
one hooked-tests "$out/hooked:$here" tests --tests
for m in $(python3 -I -c "import runpy,sys; print(*runpy.run_path(sys.argv[1])['MUTANTS'])" "$here/overlay.py"); do
  python3 -I "$here/overlay.py" "$base/src" "$out/src-$m" "$m"
  one "flight-$m" "$out/src-$m:$here" flight_main
done
