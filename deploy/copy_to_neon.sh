#!/bin/bash
# Prepares the Neon database and copies your local data into it.
# Passwords stay in .env.production, which Git ignores.
set -euo pipefail
cd "$(dirname "$0")/.."
ENV_FILE=.env.production

random() { openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-40; }

if [ ! -f "$ENV_FILE" ]; then
  echo "Paste the connection string from Neon, then press Enter."
  echo "Nothing appears while you paste. That is normal."
  # Find the address even if Neon adds words around it, such as psql '...'.
  pattern='postgres(ql)?://([^:]+):([^@]+)@([^/:?]+)(:[0-9]+)?/([A-Za-z0-9_-]+)'
  found=no
  while [ "$found" = no ] && read -rs line; do
    if [[ "$line" =~ $pattern ]]; then
      found=yes
      owner=${BASH_REMATCH[2]}
      password=${BASH_REMATCH[3]}
      host=${BASH_REMATCH[4]}
      name=${BASH_REMATCH[6]}
    else
      echo "I got ${#line} characters, but no postgresql:// address. Copy it again,"
      echo "paste it here and press Enter. To stop, press Control and C."
    fi
  done
  if [ "$found" = no ]; then
    exit 1
  fi
  # Throw away any extra pasted lines, so they never reach the terminal.
  while read -rs -t 1 line; do :; done
  if [[ "$password" == *"*"* ]]; then
    echo "The password is hidden. Click Show password in Neon, then copy again."
    exit 1
  fi

  umask 077 # only you can read the new file
  {
    # The direct address: Neon's pooler refuses some options PayTrace needs.
    echo "DB_HOST=${host/-pooler/}"
    echo "DB_PORT=5432"
    echo "DB_NAME=$name"
    echo "DB_SSLMODE=require"
    echo "DB_OWNER_USER=$owner"
    echo "DB_OWNER_PASSWORD=$password"
    echo "DB_APP_PASSWORD=$(random)"
    echo "DB_AGENT_PASSWORD=$(random)"
    echo "DB_EVALUATOR_PASSWORD=$(random)"
    echo "SECRET_KEY=$(openssl rand -hex 32)"
    echo "COOKIE_SECURE=true"
    grep '^LLM_' .env | tr -d '"'
  } > "$ENV_FILE"
  echo "Saved your settings in $ENV_FILE."
fi

backend=$(docker compose ps -q backend)
db=$(docker compose ps -q db)
if [ -z "$backend" ] || [ -z "$db" ]; then
  echo "PayTrace is not running. Run: docker compose start"
  exit 1
fi

# Run SQL on Neon, using the PostgreSQL tools in the local db container.
neon() {
  docker exec -i --env-file "$ENV_FILE" "$db" sh -c \
    'PGPASSWORD=$DB_OWNER_PASSWORD psql -X -q -At -v ON_ERROR_STOP=1 \
     "host=$DB_HOST port=$DB_PORT dbname=$DB_NAME user=$DB_OWNER_USER sslmode=$DB_SSLMODE" "$@"' \
    psql "$@"
}

echo "Creating the logins and tables on Neon..."
docker exec --env-file "$ENV_FILE" "$backend" python -m scripts.setup_database

if [ "$(neon -c 'SELECT count(*) FROM orders')" != "0" ]; then
  echo "Neon already has data, so nothing was copied."
else
  echo "Copying your data..."
  # One transaction: either everything is copied, or nothing.
  docker exec "$db" sh -c \
    'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only \
     --exclude-schema=checkpoints --exclude-table=public.alembic_version' |
    neon --single-transaction > /dev/null
fi

echo "Now on Neon:"
neon -F ': ' -c "
  SELECT 'orders', count(*) FROM orders
  UNION ALL SELECT 'cases', count(*) FROM cases
  UNION ALL SELECT 'corrections', count(*) FROM corrections
  UNION ALL SELECT 'evaluation runs', count(*) FROM eval.runs
  UNION ALL SELECT 'reviewers', count(*) FROM users"
echo "Done."
