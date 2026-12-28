#!/usr/bin/env bash
# Mutation testing with mutmut, inside the dev containers.
#
#   scripts/mutation-test.sh api|mcp-server [mutmut args...]
#   scripts/mutation-test.sh mcp-server                       # run everything
#   scripts/mutation-test.sh api run "services.fts_search*"   # one module
#   scripts/mutation-test.sh api results                      # list survivors
#   scripts/mutation-test.sh api show <mutant-name>
#
# Source is copied to /tmp in the container, so mutants/ never lands in the
# mounted tree (which would trigger the API reloader) and no database is copied.
# The mutmut cache lives there too, until the container is recreated.
set -euo pipefail

case "${1-}" in
api) container=novel-codex-api-1 ;;
mcp-server) container=novel-codex-mcp ;;
*)
	echo "usage: $0 api|mcp-server [mutmut args...]" >&2
	exit 2
	;;
esac
target=$1
shift
[[ $# -gt 0 ]] || set -- run

root=$(cd "$(dirname "$0")/.." && pwd)
work=/tmp/mutmut-work

# Replace the previous copy but keep mutants/ so reruns are incremental.
docker exec "${container}" sh -c \
	"mkdir -p ${work} && find ${work} -mindepth 1 -maxdepth 1 ! -name mutants -exec rm -rf {} +"
tar -C "${root}/${target}" \
	--exclude='*.db' --exclude='*.db-*' --exclude=__pycache__ --exclude=mutants \
	--exclude=uploads --exclude=backups --exclude=htmlcov --exclude=.pytest_cache \
	-cf - . | docker exec -i "${container}" tar -xf - -C "${work}"

tty_flag=()
[[ -t 0 && -t 1 ]] && tty_flag=(-it)
exec docker exec "${tty_flag[@]}" -w "${work}" \
	-e DATABASE_URL=sqlite:////tmp/mutmut.db "${container}" mutmut "$@"
