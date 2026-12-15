#!/usr/bin/env bash
# Supply PG_BIN or put initdb and pg_ctl on PATH. Use only a disposable cluster.
set -eu
umask 077
D=$(mktemp -d)
P=${PG_BIN:-$(dirname "$(command -v pg_ctl)")}
export OPS_TEST_PG_PORT=${OPS_TEST_PG_PORT:-55437}
export OPS_TEST_PG_PASSWORD_FILE="$D/pw" OPS_TEST_CA="$D/ca.crt"
cleanup() {
  if [ -f "$D/db/postmaster.pid" ]; then "$P/pg_ctl" -D "$D/db" -m fast stop; fi
  rm -rf "$D"
}
trap cleanup EXIT
openssl rand -hex 32 >"$D/pw"
openssl req -new -newkey rsa:2048 -nodes -x509 -days 1 -subj '/CN=Disposable Lab Root' -keyout "$D/ca.key" -out "$D/ca.crt" 2>/dev/null
openssl req -new -newkey rsa:2048 -nodes -subj '/CN=Local PG' -keyout "$D/server.key" -out "$D/server.csr" 2>/dev/null
printf 'subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n' >"$D/extensions"
openssl x509 -req -days 1 -in "$D/server.csr" -CA "$D/ca.crt" -CAkey "$D/ca.key" -CAcreateserial -extfile "$D/extensions" -out "$D/server.crt" 2>/dev/null
"$P/initdb" -D "$D/db" -U postgres -A scram-sha-256 --pwfile="$D/pw" --no-locale -E UTF8 >/dev/null
"$P/pg_ctl" -D "$D/db" -o "-k '' -h 127.0.0.1 -p $OPS_TEST_PG_PORT -c ssl=on -c ssl_cert_file=$D/server.crt -c ssl_key_file=$D/server.key" -l "$D/log" start
"$@"
