#!/bin/sh
# Start GraphDB. If the repository GRAPHDB_REPOSITORY does not exist yet (first start),
# create it and load every .ttl file in KG_DATA_DIR into it through the GraphDB REST API.
set -e

GRAPHDB_REPOSITORY="${GRAPHDB_REPOSITORY:-adient}"
KG_DATA_DIR="${KG_DATA_DIR:-/kg-data}"
LOCAL="http://localhost:7202"

graphdb -Dgraphdb.home="$GRAPHDB_HOME" "$@" &
GRAPHDB_PID=$!
trap 'kill $GRAPHDB_PID' TERM INT

echo "Waiting for GraphDB to start ..."
until curl -sf "$LOCAL/rest/repositories" > /dev/null; do sleep 2; done

if curl -sf "$LOCAL/rest/repositories/$GRAPHDB_REPOSITORY" > /dev/null; then
    echo "Repository '$GRAPHDB_REPOSITORY' already exists, not reloading"
else
    echo "Creating repository '$GRAPHDB_REPOSITORY'"
    sed "s/REPOSITORY_ID/$GRAPHDB_REPOSITORY/" /repository-config.ttl > /tmp/repository-config.ttl
    curl -sf -X POST "$LOCAL/rest/repositories" -F "config=@/tmp/repository-config.ttl"

    for file in "$KG_DATA_DIR"/*.ttl; do
        echo "Loading $file"
        curl -sf -X POST "$LOCAL/repositories/$GRAPHDB_REPOSITORY/statements" \
             -H "Content-Type: text/turtle" --data-binary "@$file"
    done
fi
echo "KG ready: $(curl -sf "$LOCAL/repositories/$GRAPHDB_REPOSITORY/size") statements in '$GRAPHDB_REPOSITORY'"

wait $GRAPHDB_PID
