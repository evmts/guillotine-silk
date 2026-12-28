// Experiment-only stand-in for native/precompiles.c. SHA-256 comes from OpenSSL. Every other
// native precompile stops the process, so an unsupported workload can never look like a pass.
#include <openssl/sha.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

static void unsupported(int id) {
  fprintf(stderr, "unsupported precompile %d in this experiment\n", id);
  exit(77);
}

int h_ecrecover(const uint8_t *hash, int parity, const uint8_t *r, const uint8_t *s, uint8_t *pub) {
  (void)hash, (void)parity, (void)r, (void)s, (void)pub;
  unsupported(1);
  return 0;
}

int h_precompile(int fork, int id, const uint8_t *in, size_t n, int64_t *gas, const uint8_t **out,
                 size_t *outn) {
  static uint8_t digest[32];
  (void)fork;
  if (id != 2)
    unsupported(id);
  int64_t fee = 60 + 12 * (int64_t)((n + 31) / 32);
  if (*gas < fee)
    return 0;
  *gas -= fee;
  SHA256(in, n, digest);
  *out = digest;
  *outn = 32;
  return 1;
}
