#!/bin/sh
# Run a command with every directory that holds a `node` executable removed from PATH,
# to test the supported no-Node mode (`make test-no-node`, CI job test-no-node).
set -eu
clean=""
old_ifs=$IFS
IFS=:
for dir in $PATH; do
  [ -n "$dir" ] || continue
  [ -x "$dir/node" ] && continue
  clean="${clean:+$clean:}$dir"
done
IFS=$old_ifs
PATH=$clean
export PATH
if command -v node >/dev/null 2>&1; then
  echo "without-node: node is still on PATH: $(command -v node)" >&2
  exit 2
fi
export FACT_SURVIVAL_EXPECT_NO_NODE=1
exec "$@"
