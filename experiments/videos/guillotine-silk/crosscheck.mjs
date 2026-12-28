// Runs the example workloads on EthereumJS, an EVM that shares no code with guillotine-silk.
// Usage: node crosscheck.mjs [output.json]    (after `npm install --ignore-scripts`)
// This does NOT run guillotine-silk. It establishes what any correct Osaka EVM must return.
import { readFileSync, writeFileSync } from 'node:fs'
import { createVM, runTx } from '@ethereumjs/vm'
import { Common, Hardfork, Mainnet } from '@ethereumjs/common'
import { createLegacyTx } from '@ethereumjs/tx'
import { createBlock } from '@ethereumjs/block'
import { createAddressFromString, createAccount, hexToBytes, bytesToHex } from '@ethereumjs/util'

const here = new URL('.', import.meta.url)
const version = JSON.parse(readFileSync(new URL('node_modules/@ethereumjs/vm/package.json', here))).version

async function run(name, change = () => {}) {
  const load = JSON.parse(readFileSync(new URL(`examples/${name}.json`, here)))
  change(load)
  if (load.hardfork !== 'OSAKA' || load.block.chain_id !== 1 || load.block.prevrandao !== 0 ||
      load.block.basefee !== 0 || load.tx.gas_price !== 0 ||
      load.accounts.some(a => Object.keys(a.storage).length || a.address.toLowerCase() === load.tx.caller.toLowerCase())) {
    throw new Error('Expected an Osaka mainnet fixture with zero fees and randomness, empty storage and an implicit caller')
  }
  const common = new Common({ chain: Mainnet, hardfork: Hardfork.Osaka })
  const vm = await createVM({ common })
  const state = vm.stateManager
  for (const a of load.accounts) {
    const at = createAddressFromString(a.address)
    await state.putAccount(at, createAccount({ nonce: BigInt(a.nonce), balance: BigInt(a.balance) }))
    await state.putCode(at, hexToBytes(a.code))
  }
  const b = load.block
  const block = createBlock({ header: {
    number: b.number, timestamp: b.timestamp, gasLimit: b.gas_limit,
    coinbase: b.coinbase, baseFeePerGas: 0,
  } }, { common, skipConsensusFormatValidation: true })
  const caller = createAddressFromString(load.tx.caller)
  await state.putAccount(caller, createAccount({ nonce: 0n, balance: 0n }))
  // An unsigned simulation, as in the project's benchmark workloads.
  const tx = createLegacyTx({ nonce: 0, gasPrice: 0, gasLimit: load.tx.gas_limit,
    to: load.tx.to, value: load.tx.value, data: load.tx.input }, { common, freeze: false })
  tx.getSenderAddress = () => caller
  tx.isSigned = () => true
  const steps = []
  vm.evm.events.on('step', (s, next) => {
    steps.push({ pc: s.pc, op: s.opcode.name, gas: Number(s.gasLeft), stack: s.stack.map(Number) })
    next?.()
  })
  const r = await runTx(vm, { tx, block, skipBalance: true, skipHardForkValidation: true })
  return {
    success: r.execResult.exceptionError === undefined,
    gas_used: Number(r.totalGasSpent),
    output_hex: bytesToHex(r.execResult.returnValue),
    opcodes: steps.length,
    steps,
  }
}

const brief = ({ steps, ...rest }) => rest
const storage = await run('storage')
const loop = await run('loop')
const result = {
  engine: `@ethereumjs/vm ${version}`,
  note: 'Independent cross-check. guillotine-silk itself was not executed.',
  storage: { ...brief(storage), steps: storage.steps },
  storage_value_2b: brief(await run('storage', (w) => { w.accounts[0].code = w.accounts[0].code.replace('602a', '602b') })),
  storage_low_gas: brief(await run('storage', (w) => { w.tx.gas_limit = 43000 })),
  loop: { ...brief(loop), first_steps: loop.steps.slice(0, 20), last_steps: loop.steps.slice(-6) },
}
const text = JSON.stringify(result, null, 1) + '\n'
if (process.argv[2]) writeFileSync(process.argv[2], text)
else process.stdout.write(text)
