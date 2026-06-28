FROM postgres:15

COPY init.sql /docker-entrypoint-initdb.d/10_init.sql

RUN printf '%s\n' \
    '#!/bin/bash' \
    'set -e' \
    'PGDATA_DIR="${PGDATA:-/var/lib/postgresql/data}"' \
    'cat >> "$PGDATA_DIR/postgresql.conf" <<CONF' \
    "listen_addresses = '*'" \
    'wal_level = replica' \
    'max_wal_senders = 10' \
    'max_replication_slots = 10' \
    'hot_standby = on' \
    'log_replication_commands = on' \
    'CONF' \
    'cat >> "$PGDATA_DIR/pg_hba.conf" <<HBA' \
    'host    replication     repl_user       0.0.0.0/0       scram-sha-256' \
    'host    all             all             0.0.0.0/0       scram-sha-256' \
    'HBA' \
    'echo "Master replication config applied."' \
    > /docker-entrypoint-initdb.d/20_setup-replication.sh \
    && chmod +x /docker-entrypoint-initdb.d/20_setup-replication.sh
