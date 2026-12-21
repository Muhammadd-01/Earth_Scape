#!/usr/bin/env bash
# Stop EarthScape big-data services in WSL. Usage: stop-wsl.sh [hdfs|yarn|kafka|all]
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/env.sh"
what="${1:-all}"
stop_kafka() { kafka-server-stop.sh 2>/dev/null || true; }
stop_yarn() { yarn --daemon stop nodemanager; yarn --daemon stop resourcemanager; }
stop_hdfs() { hdfs --daemon stop datanode; hdfs --daemon stop namenode; }
case "$what" in
  hdfs) stop_hdfs;; yarn) stop_yarn;; kafka) stop_kafka;;
  all) stop_kafka; stop_yarn; stop_hdfs;;
esac
echo "stopped: $what"
