#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the patched Cirrus calibration reader against simulated files and registers."""
from pathlib import Path
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "drivers/mfd/cirrus-cal.c").read_text()
start = source.index("static int cirrus_cal_read_file(")
end = source.index("EXPORT_SYMBOL_GPL(cirrus_cal_apply)", start)
code = r"""
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define __user
#define PAGE_SIZE 4096
#define GFP_KERNEL 0
#define kzalloc(size,flags) calloc(1, size)
#define kfree free
#define dev_err(...)
#define dev_err_ratelimited(...)
#define dev_info(...)
#define IS_ERR(f) false
#define PTR_ERR(f) (-ENOENT)
#define get_fs() 0
#define get_ds() 0
#define set_fs(x) ((void)(x))
#define filp_close(f,x) ((void)(f))
typedef int mm_segment_t;
enum { CS35L41_CAL_RDC, CS35L41_CAL_AMBIENT, CS35L41_CAL_STATUS,
       CS35L41_CAL_CHECKSUM, CS35L41_VIMON_CAL_STATUS, CS35L41_VIMON_CAL_VSC,
       CS35L41_VIMON_CAL_ISC };
#define CS35L41_CAL_VIMON_STATUS_INVALID 1
#define CS35L41_CAL_VIMON_STATUS_SUCCESS 2
struct regmap { unsigned int values[7]; };
struct cirrus_mfd_amp { int index; struct regmap *regmap; };
static struct regmap regs[2];
static struct cirrus_mfd_amp amps[] = {{0,&regs[0]}, {1,&regs[1]}};
static struct {
    int efs_cache_read[2];
    unsigned int efs_cache_rdc[2], efs_cache_vsc[2], efs_cache_isc[2],
                 efs_cache_vimon_cal[2], efs_cache_temp;
} state, *cirrus_cal = &state;
static struct cirrus_mfd_amp *cirrus_cal_get_amp_from_suffix(const char *suffix)
{
    if (!*suffix) return &amps[0];
    if (!strcmp(suffix, "_r")) return &amps[1];
    return NULL;
}
static void regmap_write(struct regmap *map, int reg, unsigned int value)
{
    map->values[reg] = value;
}

struct file { int f_pos, field; };
static struct file fixture;
static unsigned int reads, failed;
static int result;
static struct file *filp_open(const char *name, int flags, int mode)
{
    assert(flags == O_RDONLY);
    fixture.field = strstr(name,"rdc_cal") ? 0 : strstr(name,"temp_cal") ? 1 :
                    strstr(name,"vsc_cal") ? 2 : 3;
    return &fixture;
}
static int vfs_read(struct file *file, char *buf, size_t len, int *pos)
{
    assert(len == 12);
    reads++;
    if (failed & (1U << file->field)) {
        if (result == 12) memset(buf, 'x', len);
        return result;
    }
    static const int saved[] = {8001, 30, 15, 25};
    snprintf(buf, len, "%d", saved[file->field]);
    return len;
}
static int kstrtoint(const char *str, int base, int *out)
{
    char *end;
    long n = strtol(str, &end, base);
    if (end == str || *end) return -EINVAL;
    *out = n;
    return 0;
}
"""
code += "".join(line for line in source.splitlines(keepends=True)
                if line.startswith(("#define CIRRUS_CAL_", "#define CS34L40_CAL_")))
code += source[start:end]
code += r"""
int main(void)
{
    const int results[] = {-EINTR, 0, 4, 12};
    for (unsigned int i = 0; i < sizeof(results)/sizeof(*results); ++i) {
        for (int mask = 15; mask > 0; --mask) {
            memset(&state, 0, sizeof(state));
            reads = 0;
            result = results[i];
            failed = mask;
            assert(cirrus_cal_apply("") < 0);
            assert(!state.efs_cache_read[0] && reads == 4);
            if (mask & 1) assert(regs[0].values[CS35L41_CAL_RDC] == CS34L40_CAL_RDC_DEFAULT);
            if (mask & 2) assert(regs[0].values[CS35L41_CAL_AMBIENT] == CS34L40_CAL_AMBIENT_DEFAULT);
            if (mask & 4) assert(regs[0].values[CS35L41_VIMON_CAL_VSC] == 0);
            if (mask & 8) assert(regs[0].values[CS35L41_VIMON_CAL_ISC] == 0);
            if (mask & 12) assert(regs[0].values[CS35L41_VIMON_CAL_STATUS] == 1);
            failed = 0;
            assert(cirrus_cal_apply("_r") == 0 && reads == 8);
            assert(state.efs_cache_read[1] && !state.efs_cache_read[0]);
            assert(cirrus_cal_apply("") == 0 && reads == 12);
            assert(state.efs_cache_read[0]);
            assert(regs[0].values[CS35L41_CAL_RDC] == 8001);
            assert(regs[0].values[CS35L41_CAL_AMBIENT] == 30);
            assert(regs[0].values[CS35L41_VIMON_CAL_STATUS] == 2);
            assert(regs[0].values[CS35L41_VIMON_CAL_VSC] == 15);
            assert(regs[0].values[CS35L41_VIMON_CAL_ISC] == 25);
            assert(cirrus_cal_apply("") == 0 && reads == 12);
        }
    }
    assert(!cirrus_cal_apply("unknown") && reads == 12);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "test-cirrus"
    subprocess.run(["cc", "-std=gnu11", "-Werror", "-x", "c", "-", "-o", exe],
                   input=code, text=True, check=True)
    subprocess.run([exe], check=True)
print("Cirrus calibration fallback, retry and cache checks passed (60 cases)")
