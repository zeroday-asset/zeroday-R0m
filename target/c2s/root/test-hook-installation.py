#!/usr/bin/env python3
"""Exercise the actual installer functions with host mocks, not a phone emulator."""
import os
import pathlib
import subprocess
import sys
import tempfile
source = (pathlib.Path(sys.argv[1]) / 'kernel/feature/selinux_hide.c').read_text()
names = ['ksu_hook_proc_attr_write', 'ksu_hook_transaction_write', 'ksu_hook_status_open']
functions = []
for name in names:
    start = source.index('static void ' + name + '(void)')
    end = source.index('\n}\n', start) + 3
    functions.append(source[start:end])
header = r'''
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define DEFINE_MUTEX(x) pthread_mutex_t x = PTHREAD_MUTEX_INITIALIZER
#define mutex_lock(x) pthread_mutex_lock(x)
#define mutex_unlock(x) pthread_mutex_unlock(x)
#define WRITE_ONCE(x, v) __atomic_store_n(&(x), (v), __ATOMIC_RELEASE)
#define smp_wmb() __atomic_thread_fence(__ATOMIC_RELEASE)
#define pr_err(...) ((void)0)
#define pr_warn(...) ((void)0)
typedef void (*callback)(void);
struct file_operations { callback write; callback open; };
static __attribute__((unused)) DEFINE_MUTEX(ksu_hide_hook_mutex);
static struct file_operations ops[3];
static struct file_operations *g_proc_attr_fops, *g_sel_context_fops, *g_status_fops;
static callback orig_proc_pid_attr_write, orig_sel_write, orig_status_open;
static int fail_patch, patches;
static bool missing;
static void original(void) {}
static void ksu_proc_pid_attr_write(void) {}
static void ksu_sel_write(void) {}
static void ksu_status_open(void) {}
static struct file_operations *ksu_resolve_fops(const char *path) {
    sched_yield();
    if (missing) return NULL;
    return &ops[strstr(path, "/proc/") ? 0 : strstr(path, "context") ? 1 : 2];
}
static int ksu_patch_fops_slot(void **slot, void *replacement) {
    sched_yield();
    if (fail_patch) { fail_patch--; return -ENOMEM; }
    *slot = replacement;
    patches++;
    return 0;
}
'''
main = r'''
static void reset(void) {
    for (int i = 0; i < 3; i++) ops[i].write = ops[i].open = original;
    orig_proc_pid_attr_write = orig_sel_write = orig_status_open = NULL;
    g_proc_attr_fops = g_sel_context_fops = g_status_fops = NULL;
    fail_patch = patches = 0;
    missing = false;
}
static void install_all(void) {
    ksu_hook_proc_attr_write(); ksu_hook_transaction_write(); ksu_hook_status_open();
}
static void *worker(void *unused) {
    (void)unused;
    for (int i = 0; i < 100; i++) install_all();
    return NULL;
}
int main(void) {
    pthread_t threads[16];
    for (int round = 0; round < 100; round++) {
        reset();
        for (int i = 0; i < 16; i++) assert(!pthread_create(&threads[i], NULL, worker, NULL));
        for (int i = 0; i < 16; i++) assert(!pthread_join(threads[i], NULL));
        assert(patches == 3);
        assert(orig_proc_pid_attr_write == original);
        assert(orig_sel_write == original);
        assert(orig_status_open == original);
    }
    void (*installers[])(void) = {ksu_hook_proc_attr_write, ksu_hook_transaction_write, ksu_hook_status_open};
    callback *saved[] = {&orig_proc_pid_attr_write, &orig_sel_write, &orig_status_open};
    callback replacements[] = {ksu_proc_pid_attr_write, ksu_sel_write, ksu_status_open};
    for (int i = 0; i < 3; i++) {
        reset(); fail_patch = 1; installers[i]();
        assert(*saved[i] == NULL && patches == 0);
        installers[i](); assert(*saved[i] == original && patches == 1);
        reset(); missing = true; installers[i]();
        assert(*saved[i] == NULL && patches == 0);
        missing = false; installers[i](); assert(*saved[i] == original && patches == 1);
        reset();
        if (i == 2) ops[i].open = replacements[i]; else ops[i].write = replacements[i];
        installers[i](); assert(*saved[i] == NULL && patches == 0);
    }
    puts("PASS: 100 concurrent-install rounds, allocation-failure retry, absent-path retry, self-hook refusal");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp)
    (path / 'test.c').write_text(header + '\n'.join(functions) + main)
    subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-pthread', '-fsanitize=address,undefined', '-g', str(path / 'test.c'), '-o', str(path / 'test')], check=True)
    subprocess.run([str(path / 'test')], check=True, env={**os.environ, 'ASAN_OPTIONS': 'detect_leaks=0'})
