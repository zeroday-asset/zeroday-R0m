#!/usr/bin/env bash
set -eo pipefail
[[ "${TARGET_CODENAME:?}" == c2s && -d "${WORK_DIR:?}/system/system" ]]
source "$SRC_DIR/scripts/utils/common_utils.sh"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
python3 "$SRC_DIR/target/c2s/personal-debloat/plan.py" "$WORK_DIR" "$stage/report.json"
python3 - "$stage/report.json" > "$stage/removals.tsv" <<'PY'
import json,sys
for x in json.load(open(sys.argv[1]))["remove"]:
    print(x["partition"],x["path"],sep="\t")
PY
while IFS=$'\t' read -r partition path; do
    [[ -n "$partition" && -n "$path" ]]
    DELETE_FROM_WORK_DIR "$partition" "$path"
    [[ ! -e "$WORK_DIR/$partition/$path" ]] || { echo "Removal failed: $partition/$path" >&2; exit 1; }
done < "$stage/removals.tsv"
dest="$WORK_DIR/system/system/etc/artisan-personal-debloat.json"
[[ ! -e "$dest" ]]
install -m644 "$stage/report.json" "$dest"
SET_METADATA system "${dest#"$WORK_DIR/system/"}" 0 0 644 u:object_r:system_file:s0
