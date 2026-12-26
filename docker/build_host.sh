#!/bin/bash
# Compile the authors' localisation for the PC, once per flight and variant.
# usage: build_host.sh GAP9_FOLDER FLIGHTS_FOLDER OUTPUT_FOLDER
# Variants (the upstream files are copied and changed only in the copy):
#   single      PARALLEL undefined: the authors' single-core functions of MCL_utils.c
#   multi       as shipped: the authors' eight-core functions of smcl.c
#               (threads on a PC do not start together like the cores of the GAP9, so the shared
#               variable r gives results here that say nothing about the chip)
#   multi_r     multi, with a private copy of the shared variable r in cluster_resample()
#   focal       single, with the focal length scaled to the 256 x 192 image like the centre
set -euo pipefail
gap9=$(realpath "$1"); flights=$(realpath "$2"); mkdir -p "$3"; out=$(realpath "$3")
here=$(dirname "$(realpath "$0")")

for variant in single multi multi_r focal; do
    src=$out/src_$variant
    mkdir -p "$src"
    cp -r "$gap9"/smcl.c "$gap9"/MCL_utils.c "$gap9"/best_float32.h "$gap9"/inc "$gap9"/data "$src"/
    case $variant in
    single|focal)
        sed -i 's/^#define PARALLEL$/\/\/ &/' "$src/smcl.c" ;;
    multi_r)
        sed -i '/^void cluster_resample(void \*args)/,/^}/{
            s/\br\b/r_private/g
            s/int core_id = pi_core_id();/&\n    float r_private = r;/
        }' "$src/smcl.c" ;;
    esac
    if [ "$variant" = focal ]; then
        # 1 / (587.30490585 * 0.4), -121.573888788 * k_inv1; the same for the rows
        sed -i -e 's/^#define k_inv1 0.00170269f/#define k_inv1 0.00425673f/' \
               -e 's/^#define k_inv3 -0.20700302f/#define k_inv3 -0.51750750f/' \
               -e 's/^#define k_inv5 0.0016986f/#define k_inv5 0.00424650f/' \
               -e 's/^#define k_inv6 -0.14943851f/#define k_inv6 -0.37359628f/' "$src/inc/MCL_config.h"
    fi
    flags=(-O2 -std=gnu11 -w ${EXTRA_CFLAGS:-} -DFREQ_FC=370 -DFREQ_CL=370 -DFREQ_PE=360
           -DCONFIG_DRIVER_OV5647_FORMAT=1 -DCONFIG_DRIVER_OV5647_FORMAT_VGA
           -DCONFIG_DRIVER_OV5647_FORMAT_WIDTH=640 -DCONFIG_DRIVER_OV5647_FORMAT_HEIGHT=480
           -DSLAVE_STACK_SIZE=1024 -I"$here/host" -I"$src" -I"$src/inc" -I"$src/data")
    gcc "${flags[@]}" -c "$src/MCL_utils.c" -o "$src/MCL_utils.o"
    gcc "${flags[@]}" -c "$here/host/host_main.c" -o "$src/host_main.o"
    for flight in "$flights"/F*; do
        name=$(basename "$flight")
        gcc "${flags[@]}" -DRUN_FROM_FILE -Dmain=firmware_main -I"$flight" -c "$src/smcl.c" -o "$src/$name.o"
        gcc "$src/$name.o" "$src/MCL_utils.o" "$src/host_main.o" ${EXTRA_CFLAGS:-} -lm -lpthread -o "$out/${name}_$variant"
    done
done
