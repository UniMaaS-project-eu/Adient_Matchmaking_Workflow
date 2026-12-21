# Knowledge Graph: GraphDB with the Adient MSC KG loaded on first start.
FROM ontotext/graphdb:10.3.3

COPY repository-config.ttl /repository-config.ttl
COPY entrypoint.sh /entrypoint.sh
COPY Adient_RDF_dataset_latest.ttl /kg-data/

ENV GRAPHDB_REPOSITORY=adient \
    KG_DATA_DIR=/kg-data \
    GDB_JAVA_OPTS=-Dgraphdb.connector.port=7202

EXPOSE 7202

# Healthy once the repository exists and holds data
HEALTHCHECK --interval=5s --retries=30 \
  CMD curl -sf "http://localhost:7202/repositories/$GRAPHDB_REPOSITORY/size" | grep -qv '^0$'

ENTRYPOINT ["sh", "/entrypoint.sh"]
