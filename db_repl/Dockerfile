FROM postgres:15

RUN printf '%s\n' \
    '#!/bin/bash' \
    'set -e' \
    'PGDATA_DIR="${PGDATA:-/var/lib/postgresql/data}"' \
    'MASTER_HOST="${MASTER_HOST:-db}"' \
    'MASTER_PORT="${MASTER_PORT:-5432}"' \
    'REPL_USER="${REPL_USER:-repl_user}"' \
    'REPL_PASSWORD="${REPL_PASSWORD:-repl_pass}"' \
    'export PGPASSWORD="$REPL_PASSWORD"' \
    'if [ ! -s "$PGDATA_DIR/PG_VERSION" ]; then' \
    '    echo "Ожидание готовности master..."' \
    '    until pg_isready -h "$MASTER_HOST" -p "$MASTER_PORT" -U "$REPL_USER"; do' \
    '        echo "master не готов, ждём 2с..."; sleep 2' \
    '    done' \
    '    echo "Очистка каталога данных реплики..."' \
    '    rm -rf "${PGDATA_DIR:?}/"*' \
    '    echo "pg_basebackup с master..."' \
    '    pg_basebackup -h "$MASTER_HOST" -p "$MASTER_PORT" -U "$REPL_USER" -D "$PGDATA_DIR" -Fp -Xs -P -R -S replica_slot' \
    '    chmod 0700 "$PGDATA_DIR"' \
    '    echo "Реплика настроена как standby."' \
    'fi' \
    'exec docker-entrypoint.sh postgres' \
    > /usr/local/bin/replica-entrypoint.sh \
    && chmod +x /usr/local/bin/replica-entrypoint.sh

ENTRYPOINT ["replica-entrypoint.sh"]
