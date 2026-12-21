#!/usr/bin/env bash
# One-time setup of JDK 11, Hadoop 3.4.3 (single node) and Kafka 3.9.1 (KRaft) inside WSL.
# Expects the verified archives in $ES_INFRA/dl (see docs/INSTALLATION_GUIDE.md). Idempotent.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
source "$HERE/env.sh"
cd "$ES_INFRA"
mkdir -p data/namenode data/datanode data/hadoop-tmp data/kafka-logs logs
[ -d jdk ] || { mkdir jdk && tar -xzf dl/jdk11.tar.gz -C jdk --strip-components=1; }
[ -d hadoop ] || { tar -xzf dl/hadoop-3.4.3.tar.gz && mv hadoop-3.4.3 hadoop; }
[ -d kafka ] || { tar -xzf dl/kafka_2.13-3.9.1.tgz && mv kafka_2.13-3.9.1 kafka; }
cp "$HERE/../hadoop/etc/"*.xml "$HADOOP_CONF_DIR/"
grep -q "EARTHSCAPE" "$HADOOP_CONF_DIR/hadoop-env.sh" || cat >> "$HADOOP_CONF_DIR/hadoop-env.sh" <<ENV
# EARTHSCAPE
export JAVA_HOME=$JAVA_HOME
export HADOOP_LOG_DIR=$ES_INFRA/logs
export HADOOP_HEAPSIZE_MAX=768m
ENV
sed "s#^log.dirs=.*##" "$HERE/../kafka/server.properties" > "$ES_INFRA/kafka-server.properties"
echo "log.dirs=$ES_INFRA/data/kafka-logs" >> "$ES_INFRA/kafka-server.properties"
if [ ! -f data/namenode/current/VERSION ]; then
  hdfs namenode -format -nonInteractive -force -clusterId earthscape
fi
if [ ! -f data/kafka-logs/meta.properties ]; then
  kafka-storage.sh format -t "$(kafka-storage.sh random-uuid)" -c "$ES_INFRA/kafka-server.properties"
fi
echo "Setup complete. Start services with: bash $HERE/start-wsl.sh"
