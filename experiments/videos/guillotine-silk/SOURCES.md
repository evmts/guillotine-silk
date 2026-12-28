# Sources

All read on 2026-12-25 without signing in.

| Used for | Source |
| --- | --- |
| Purpose, 66,652 results in three modes, 1,619-case control, cfbox | [README.md](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/README.md) |
| Speed tables, profile counts | [BENCHMARKS.md](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/BENCHMARKS.md) |
| Container workflow | [scripts/cf_run.sh](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/scripts/cf_run.sh) |
| Runner arguments and output | [src/bench.silk](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/src/bench.silk) |
| Tiers, visits, jump proof | [src/vm.silk](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/src/vm.silk) |
| Schedule items, fusion | [src/analysis.silk](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/src/analysis.silk) |
| Example bytecode, 22,224 gas | [src/tests.silk](https://github.com/evmts/guillotine-silk/blob/832d05c9bac2050b98242f307cd9b2967b126c48/src/tests.silk) |
| Code size and unit tests over time | archives of `0bddd29` (2026-12-06), `ce34d9a` (2026-12-06) and `832d05c` (2026-12-25) from codeload.github.com |
| Other Guillotine implementations | READMEs of evmts/guillotine, guillotine-c, guillotine-swift and guillotine-go at the commits in `facts.py` |
| npm downloads | registry.npmjs.org search response, saved in `data/npm.json` |
| Revm users | [bluealloy/revm README](https://github.com/bluealloy/revm/blob/main/README.md), `main` on that date |
| evmone interface | [ethereum/evmone README](https://github.com/ethereum/evmone/blob/master/README.md), `master` on that date |

## Unavailable

- GitHub stars, forks, issues, pull requests and traffic: the GitHub API and web pages refused access
  from the build environment.
- Production users of guillotine-silk: none are named in its README.
- Downloads of Silk builds: the repository documents no published builds.

`@tevm/guillotine` is the TypeScript binding for the Zig engine. Its downloads say nothing about use of
the Silk port.

## Code excerpts

`engineering` shows five short excerpts of guillotine-silk (MIT License) with file and line numbers.
`verify_sources.py` compares them with the source. Everything else on screen is original.
