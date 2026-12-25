#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the patched capture code on the host with simulated user accesses."""
from pathlib import Path
import subprocess
import sys
import tempfile

kernel = Path(sys.argv[1]) / "kernel"
source = (kernel / "sulog/event.c").read_text()
header = (kernel / "runtime/ksud.h").read_text()


def section(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


# Use the pinned driver's own layouts, limits, capture and entry points.
code = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#define __packed __attribute__((packed))
#define __user
#include "uapi/sulog.h"
typedef int gfp_t;
typedef uint32_t compat_uptr_t;
#define unlikely(x) (x)
#define in_compat_syscall() false
#define fatal_signal_pending(task) false
#define ERR_PTR(x) ((void *)(intptr_t)(x))
#define IS_ERR(x) ((uintptr_t)(x) >= (uintptr_t)-4095)
#define untagged_addr(x) (x)
#define min(a,b) ((a) < (b) ? (a) : (b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define check_add_overflow __builtin_add_overflow
#define kzalloc(n,gfp) calloc(1,n)
#define kfree free
#define ksu_event_queue_drop(q) abort()
#define ksu_sulog_fill_task_info(e,t,r) ((e)->event_type = (t))
static bool enabled;
#define ksu_sulog_is_enabled() enabled
static const void *fault;
#define get_user(value,addr) ((const void *)(addr) == fault ? -EFAULT : ((value) = *(addr), 0))
#define compat_ptr(n) ((n) == 1 ? "su" : (n) == 2 ? "id" : NULL)
static long strncpy_from_user_nofault(char *out, const void *in, size_t n)
{
    if (in == fault)
        return -EFAULT;
    size_t len = strnlen(in, n - 1);
    memcpy(out, in, len);
    out[len] = 0;
    return len ? len + 1 : 0;
}
"""
code += section(header, "struct user_arg_ptr {", "int ksu_handle_execveat_ksud")
code += "".join(line for line in source.splitlines(keepends=True) if line.startswith("#define KSU_SULOG_MAX_"))
code += section(source, "struct ksu_sulog_pending_event {", "static void ksu_sulog_fill_task_info")
code += section(source, "static __u32 ksu_sulog_copy_empty_string", "static struct ksu_sulog_pending_event *ksu_sulog_capture_grant_root")
code += section(source, "static void ksu_sulog_free_pending", "void ksu_sulog_emit_pending")
code += r"""
static void expect(struct ksu_sulog_pending_event *p, int type, const char *args)
{
    assert(p && p->event_type == type);
    struct ksu_sulog_event *e = p->payload;
    assert(p->payload_len == sizeof(*e) + e->filename_len + e->argv_len);
    assert(p->payload_len <= KSU_SULOG_MAX_PAYLOAD_LEN);
    assert(e->argv_len == strlen(args) + 1);
    assert(!strcmp((char *)(e + 1), "/system/bin/su"));
    assert(!memcmp((char *)(e + 1) + e->filename_len, args, e->argv_len));
    ksu_sulog_free_pending(p);
}

int main(void)
{
    const char *path = "/system/bin/su";
    const char *native[] = {"su", "-c", "id", NULL};
    struct user_arg_ptr argv = { .ptr.native = native };
    const int exec = KSU_SULOG_EVENT_ROOT_EXECVE;
    assert(!ksu_sulog_capture_manual_execve(path, &argv, 0));
    enabled = true;
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "su -c id");
    expect(ksu_sulog_capture_root_execve(path, native, 0), exec, "su -c id");
    expect(ksu_sulog_capture_sucompat(path, native, 0), KSU_SULOG_EVENT_SUCOMPAT, "su -c id");
    expect(ksu_sulog_capture_manual_execve(path, NULL, 0), exec, "");
    fault = &native[1];
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "");
    fault = native[2];
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "");
    fault = NULL;
    argv.ptr.native = NULL;
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "");
    char big[KSU_SULOG_MAX_ARG_CHUNK * 2];
    memset(big, 'x', sizeof(big));
    big[sizeof(big) - 1] = 0;
    const char *many[32] = {0};
    for (int i = 0; i < 31; ++i)
        many[i] = big;
    argv.ptr.native = many;
    char buf[6] = "guard";
    assert(ksu_sulog_flatten_argv(&argv, buf, 0) == 0 && buf[0] == 'g');
    assert(ksu_sulog_flatten_argv(&argv, buf, 4) == 4 && !strcmp(buf, "xxx") && buf[4] == 'd');
    struct ksu_sulog_pending_event *p = ksu_sulog_capture_manual_execve(path, &argv, 0);
    assert(p && p->payload_len == KSU_SULOG_MAX_PAYLOAD_LEN);
    assert(((char *)p->payload)[p->payload_len - 1] == 0);
    ksu_sulog_free_pending(p);
#ifdef CONFIG_COMPAT
    compat_uptr_t small[] = {1, 2, 0};
    argv.is_compat = true;
    argv.ptr.compat = small;
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "su id");
    fault = &small[0];
    expect(ksu_sulog_capture_manual_execve(path, &argv, 0), exec, "");
#endif
}
"""

with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "test-sulog"
    for flags in ([], ["-DCONFIG_COMPAT"]):
        subprocess.run(["cc", "-std=gnu11", "-Werror", "-I", kernel / "include",
                        *flags, "-x", "c", "-", "-o", exe], input=code, text=True, check=True)
        subprocess.run([exe], check=True)
print("SU Log capture tests passed with CONFIG_COMPAT enabled and disabled")
