#!/usr/bin/env bash
# Shared environment for the EarthScape WSL big-data profile.
export ES_INFRA="${ES_INFRA:-$HOME/earthscape-infra}"
export JAVA_HOME="$ES_INFRA/jdk"
export HADOOP_HOME="$ES_INFRA/hadoop"
export HADOOP_CONF_DIR="$HADOOP_HOME/etc/hadoop"
export KAFKA_HOME="$ES_INFRA/kafka"
export HADOOP_HEAPSIZE_MAX=768m
export KAFKA_HEAP_OPTS="-Xmx512m -Xms256m"
# Bind IPv4 so the Windows host can reach the broker through WSL localhost forwarding (127.0.0.1)
export KAFKA_OPTS="-Djava.net.preferIPv4Stack=true"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$KAFKA_HOME/bin:$PATH"
