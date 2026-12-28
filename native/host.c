// Host shim for guillotine-silk: process arguments, files, clocks, JSON
// (yyjson), fork-based worker pools and sorting. The EVM itself is Silk.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <yyjson.h>

static int g_argc;
static char **g_argv;

// Nested EVM calls recurse up to 1025 frames deep. Re-exec once with a large
// main-thread stack so the interpreter never needs a hand-made stack.
__attribute__((constructor)) static void h_startup(int argc, char **argv) {
  g_argc = argc;
  g_argv = argv;
  if (getenv("GUILLOTINE_SILK_STACK"))
    return;
  struct rlimit lim;
  const rlim_t want = (rlim_t)1 << 30;
  if (getrlimit(RLIMIT_STACK, &lim) == 0 && lim.rlim_cur != RLIM_INFINITY &&
      lim.rlim_cur < want) {
    lim.rlim_cur = lim.rlim_max == RLIM_INFINITY || lim.rlim_max > want
                       ? want
                       : lim.rlim_max;
    if (setrlimit(RLIMIT_STACK, &lim) == 0) {
      setenv("GUILLOTINE_SILK_STACK", "1", 1);
      execv("/proc/self/exe", argv);
    }
  }
}

int h_argc(void) { return g_argc; }
const char *h_argv(int i) { return i >= 0 && i < g_argc ? g_argv[i] : ""; }
const char *h_getenv(const char *name) { return getenv(name); }

void h_write(int fd, const uint8_t *p, size_t n) {
  while (n) {
    ssize_t k = write(fd, p, n);
    if (k < 0) {
      if (errno == EINTR)
        continue;
      perror("write");
      _exit(1);
    }
    if (!k) _exit(1);
    p += k;
    n -= (size_t)k;
  }
}

uint64_t h_now_ns(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t))
    abort();
  return (uint64_t)t.tv_sec * 1000000000ULL + (uint64_t)t.tv_nsec;
}

void h_exit(int code) { _exit(code); }

// Zeroed, 64-byte aligned storage. Out of memory is fatal.
uint8_t *h_alloc(size_t n) {
  n = (n + 63) & ~(size_t)63;
  if (!n)
    n = 64;
  void *p = aligned_alloc(64, n);
  if (!p)
    abort();
  memset(p, 0, n);
  return p;
}
uint8_t *h_alloc_raw(size_t n) {
  n = (n + 63) & ~(size_t)63;
  if (!n)
    n = 64;
  void *p = aligned_alloc(64, n);
  if (!p)
    abort();
  return p;
}
// Lazily committed zero pages for the shared EVM stack region.
uint8_t *h_map(size_t n) {
  void *p = mmap(NULL, n, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  if (p == MAP_FAILED)
    abort();
  return p;
}
void h_free(uint8_t *p) { free(p); }
void h_copy(uint8_t *d, const uint8_t *s, size_t n) {
  if (n)
    memcpy(d, s, n);
}
void h_move(uint8_t *d, const uint8_t *s, size_t n) {
  if (n)
    memmove(d, s, n);
}
void h_zero(uint8_t *d, size_t n) {
  if (n)
    memset(d, 0, n);
}
int h_cmp(const uint8_t *a, const uint8_t *b, size_t n) {
  return n ? memcmp(a, b, n) : 0;
}

static int cmp_key32(const void *a, const void *b) { return memcmp(a, b, 32); }
void h_sort_key32(uint8_t *p, size_t n, size_t size) {
  if (n > 1)
    qsort(p, n, size, cmp_key32);
}
static int cmp_u64(const void *a, const void *b) {
  uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b;
  return (x > y) - (x < y);
}
void h_sort_u64(uint64_t *p, size_t n) {
  if (n > 1)
    qsort(p, n, 8, cmp_u64);
}

// ---- JSON ------------------------------------------------------------------
typedef struct {
  int obj;
  yyjson_obj_iter o;
  yyjson_arr_iter a;
} HIter;

yyjson_doc *h_json_read(const char *path) {
  yyjson_read_err err;
  yyjson_doc *doc = yyjson_read_file(path, 0, NULL, &err);
  if (!doc)
    fprintf(stderr, "%s: %s\n", path, err.msg);
  return doc;
}
yyjson_val *h_json_root(yyjson_doc *doc) { return yyjson_doc_get_root(doc); }
void h_json_free(yyjson_doc *doc) { yyjson_doc_free(doc); }
yyjson_val *h_get(yyjson_val *v, const uint8_t *key, size_t n) {
  return yyjson_obj_getn(v, (const char *)key, n);
}
size_t h_len(yyjson_val *v) {
  return yyjson_is_arr(v) ? yyjson_arr_size(v)
                          : yyjson_is_obj(v) ? yyjson_obj_size(v) : 0;
}
yyjson_val *h_at(yyjson_val *v, size_t i) { return yyjson_arr_get(v, i); }
// 0 absent/other, 1 string, 2 unsigned integer, 3 array, 4 object, 5 null
int h_kind(yyjson_val *v) {
  if (!v)
    return 0;
  if (yyjson_is_str(v))
    return 1;
  if (yyjson_is_uint(v))
    return 2;
  if (yyjson_is_arr(v))
    return 3;
  if (yyjson_is_obj(v))
    return 4;
  if (yyjson_is_null(v))
    return 5;
  return 0;
}
const uint8_t *h_str(yyjson_val *v, size_t *n) {
  const char *s = yyjson_get_str(v);
  *n = s ? yyjson_get_len(v) : 0;
  return (const uint8_t *)(s ? s : "");
}
uint64_t h_uint(yyjson_val *v) { return yyjson_get_uint(v); }
HIter *h_iter(yyjson_val *v) {
  HIter *it = calloc(1, sizeof(*it));
  if (!it)
    abort();
  if (yyjson_is_obj(v)) {
    it->obj = 1;
    yyjson_obj_iter_init(v, &it->o);
  } else if (yyjson_is_arr(v)) {
    it->obj = 0;
    yyjson_arr_iter_init(v, &it->a);
  } else
    it->obj = 2;
  return it;
}
// Advance. Returns the value, or NULL at the end (and frees the iterator).
yyjson_val *h_next(HIter *it, yyjson_val **key) {
  yyjson_val *v = NULL;
  *key = NULL;
  if (it->obj == 1) {
    yyjson_val *k = yyjson_obj_iter_next(&it->o);
    if (k) {
      *key = k;
      v = yyjson_obj_iter_get_val(k);
    }
  } else if (it->obj == 0)
    v = yyjson_arr_iter_next(&it->a);
  if (!v)
    free(it);
  return v;
}

// ---- Files and workers -----------------------------------------------------
static char **paths;
static size_t files;
static int walk_visit(const char *path, const struct stat *st, int type) {
  (void)st;
  if (type == FTW_DNR || type == FTW_NS) {
    fprintf(stderr, "cannot traverse fixture path: %s\n", path);
    return 1;
  }
  size_t n = strlen(path);
  if (type == FTW_F && n > 5 && !strcmp(path + n - 5, ".json")) {
    if (files % 1024 == 0) {
      paths = realloc(paths, (files + 1024) * sizeof(char *));
      if (!paths)
        abort();
    }
    paths[files] = strdup(path);
    if (!paths[files])
      return 1;
    files++;
  }
  return 0;
}
static int cmp_path(const void *a, const void *b) {
  return strcmp(*(char *const *)a, *(char *const *)b);
}
// Collect every .json file below dir. Returns the count, or -1 on error.
long h_walk(const char *dir) {
  if (ftw(dir, walk_visit, 32))
    return -1;
  qsort(paths, files, sizeof(char *), cmp_path);
  return (long)files;
}
const char *h_walk_path(size_t i) { return paths[i]; }

// Shared counters for forked workers.
uint64_t *h_shared(size_t words) {
  void *p = mmap(NULL, words * 8, PROT_READ | PROT_WRITE,
                 MAP_SHARED | MAP_ANONYMOUS, -1, 0);
  if (p == MAP_FAILED)
    abort();
  return p;
}
uint64_t h_fetch_add(uint64_t *p, uint64_t x) {
  return atomic_fetch_add((_Atomic uint64_t *)p, x);
}
static pid_t workers[255];
static int launched, launch_error;
// Fork n-1 children. Returns this process's worker index: 0 in the parent.
int h_fork_workers(int n) {
  launched = launch_error = 0;
  fflush(NULL);
  for (int i = 1; i < n; i++) {
    if (launched == (int)(sizeof workers / sizeof workers[0])) {
      launch_error = 1;
      break;
    }
    pid_t pid = fork();
    if (pid < 0) {
      perror("fork");
      launch_error = 1;
      break;
    }
    if (pid == 0)
      return i;
    workers[launched++] = pid;
  }
  return 0;
}
// Wait for our workers only. Any launch, wait or child error fails the run.
int h_join_workers(void) {
  int bad = launch_error;
  while (launched) {
    pid_t pid = workers[--launched], result;
    int status;
    do {
      result = waitpid(pid, &status, 0);
    } while (result < 0 && errno == EINTR);
    if (result < 0) {
      perror("waitpid");
      bad++;
    } else if (!WIFEXITED(status) || WEXITSTATUS(status) != 0) {
      bad++;
    }
  }
  return bad;
}

// Output errors must fail the command, including delayed errors on close.
int h_trace_open(const char *path) {
  if (!strcmp(path, "-"))
    return STDOUT_FILENO;
  int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0666);
  if (fd < 0)
    perror(path);
  return fd;
}
int h_trace_close(int fd) { return close(fd); }
