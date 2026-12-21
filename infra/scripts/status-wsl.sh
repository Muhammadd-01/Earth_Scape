#!/usr/bin/env bash
HERE="$(cd "$(dirname "$0")" && pwd)"; source "$HERE/env.sh"
jps 2>/dev/null | grep -vE "Jps$" || echo "no java processes"
