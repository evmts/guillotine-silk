// Container-only fault injection for native/host.c. Link with --wrap for the
// three calls below so no real processes or unreadable directories are needed.
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <ftw.h>
#include <sys/wait.h>
#include <unistd.h>

long h_walk(const char *);
int h_fork_workers(int);
int h_join_workers(void);

static int traversal_error;
int __wrap_ftw(const char *path, int (*visit)(const char *, const struct stat *, int), int limit) {
  (void)path;
  (void)limit;
  assert(visit("ok.json", NULL, FTW_F) == 0);
  return visit("unreadable", NULL, traversal_error);
}

static pid_t next_pid;
pid_t __wrap_fork(void) { return ++next_pid; }

static int waits, wait_error;
pid_t __wrap_waitpid(pid_t pid, int *status, int options) {
  assert(options == 0);
  waits++;
  if (waits == 1) {
    assert(pid == 2);
    errno = wait_error;
    return -1;
  }
  if (pid == 2) {
    assert(wait_error == EINTR && waits == 2);
    *status = 1 << 8;
  } else {
    assert(pid == 1);
    *status = 0;
  }
  return pid;
}

int main(void) {
  traversal_error = FTW_DNR;
  assert(h_walk(".") == -1);
  traversal_error = FTW_NS;
  assert(h_walk(".") == -1);
  wait_error = EINTR;
  assert(h_fork_workers(3) == 0);
  assert(h_join_workers() == 1 && waits == 3);
  waits = next_pid = 0;
  wait_error = ECHILD;
  assert(h_fork_workers(3) == 0);
  assert(h_join_workers() == 1 && waits == 2);
  return 0;
}
