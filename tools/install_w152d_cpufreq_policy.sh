#!/usr/bin/env bash
set -euo pipefail

root=${1:?Usage: install_w152d_cpufreq_policy.sh image-root}
min_khz=1000000

install -d "$root/etc/sysfs.d"
printf 'devices/system/cpu/cpufreq/policy0/scaling_min_freq = %s\n' "$min_khz" \
    > "$root/etc/sysfs.d/50-w152d-cpufreq.conf"

# Keep the base image's startup settings consistent with sysfsutils.
defaults=$root/etc/default/cpufrequtils
if [[ -f $defaults ]]; then
    sed -i -E "s/^[[:blank:]]*MIN_SPEED=.*/MIN_SPEED=\"$min_khz\"/" "$defaults"
fi
