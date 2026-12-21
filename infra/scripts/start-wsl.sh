#!/usr/bin/env bash
# Start EarthScape big-data services in WSL. Usage: start-wsl.sh [hdfs|yarn|kafka|all]  (default all)
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/env.sh"
what="${1:-all}"
start_hdfs() {
  setsid hdfs --daemon start namenode < /dev/null; setsid hdfs --daemon start datanode < /dev/null
  for i in $(seq 1 30); do hdfs dfsadmin -safemode get 2>/dev/null | grep -q OFF && break; sleep 2; done
  hdfs dfs -mkdir -p /earthscape/raw/{satellite,weather,sensors} /earthscape/processed/{temperature,precipitation,emissions} \
    /earthscape/analytics/{trends,correlations,anomalies,quality} /earthscape/predictions /earthscape/reports /earthscape/models \
    /earthscape/jobs /earthscape/backups /user/earthscape /tmp
  hdfs dfs -chmod 1777 /tmp
  hdfs dfs -chown -R earthscape /earthscape /user/earthscape
  echo "HDFS up: http://localhost:9870"
}
start_yarn() { setsid yarn --daemon start resourcemanager < /dev/null; setsid yarn --daemon start nodemanager < /dev/null; echo "YARN up: http://localhost:8088"; }
start_kafka() {
  if jps | grep -q " Kafka$"; then echo "Kafka already running"; return; fi
  setsid nohup kafka-server-start.sh "$ES_INFRA/kafka-server.properties" > "$ES_INFRA/logs/kafka.out" 2>&1 &
  for i in $(seq 1 30); do kafka-topics.sh --bootstrap-server localhost:9092 --list >/dev/null 2>&1 && break; sleep 2; done
  kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists --topic earthscape.sensors.raw --partitions 3 --replication-factor 1
  echo "Kafka up: localhost:9092"
}
case "$what" in
  hdfs) start_hdfs;; yarn) start_yarn;; kafka) start_kafka;;
  all) start_hdfs; start_yarn; start_kafka;;
  *) echo "unknown: $what"; exit 1;;
esac
