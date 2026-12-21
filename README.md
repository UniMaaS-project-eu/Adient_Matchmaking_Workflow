# Adient Matchmaking: Argo workflow

Selects the Adient sites that will carry out a customer order. The knowledge graph (GraphDB) is
always running. Every order starts one workflow run with three steps, which exchange their files
through MinIO (S3):

```
 requirement_model ──► Query-Generation ──► Formal-Models-Engine ──► Planning-Scheduling-Manager
                         ▲          │              ▲      │                ▲        │
                  SPARQL │          ▼              │      ▼                │        ▼
                      GraphDB     subgraph.json ───┘    model.json ────────┘   solution.json
                                  └────────── MinIO: my-bucket/adient/<workflow name>/ ─────────┘
```

| Path | What it is |
|---|---|
| `deploy/config.yaml` | **All settings**: GraphDB address, objective weights, MinIO |
| `deploy/graphdb.yaml` | The knowledge graph service |
| `deploy/rbac.yaml` | The account the workflow steps run with |
| `deploy/adient-matchmaking-workflow-template.yaml` | The workflow |
| `Adient_*/` | Code and Dockerfile of each image |
| `build-images.sh` | Builds and pushes the images |
| `example/rm.json` | An example Requirement Model (RM) |

## Requirements

- A Kubernetes cluster with Argo Workflows 3.4 or later, and the MinIO used by the Aegean workflow (namespace `approach`)
- `kubectl` and the `argo` command-line tool, connected to that cluster
- The images are public on Docker Hub (`unimaas/adient-*:1.0.0`), so nothing needs to be built to deploy.
  Docker and push access to the `unimaas` account are only needed to publish a new version.

To use another registry, replace the image prefix once:
`sed -i 's#unimaas/adient#<registry>/adient#g' build-images.sh deploy/*.yaml`

## 1. Images

Only after changing the code or the KG data, publish a new version and use its tag in `deploy/*.yaml`:

```bash
docker login
sh build-images.sh 1.0.1
```

## 2. Configure

Open `deploy/config.yaml` and check the values:

| Setting | Meaning | Default |
|---|---|---|
| `GRAPHDB_URL` | Address of the knowledge graph | `http://adient-kg-graphdb:7202` |
| `GRAPHDB_REPOSITORY` | GraphDB repository | `adient` |
| `WEIGHT_TRANSPORT_COST`, `WEIGHT_LEAD_TIME`, `WEIGHT_LOAD` | Weights of the objective | `0.4`, `0.4`, `0.2` |
| `endpoint`, `bucket` | MinIO storage | `minio.argo.svc.cluster.local:9000`, `my-bucket` |

The workflow uses the same MinIO, bucket and login as the Aegean workflow. Only the secret
`my-minio-cred` must be copied, because a workflow can only read secrets of its own namespace.
Create the namespace and copy the secret from `approach`:

```bash
kubectl create namespace adient-matchmaking

kubectl create secret generic my-minio-cred -n adient-matchmaking \
  --from-literal=accesskey="$(kubectl get secret my-minio-cred -n approach -o jsonpath='{.data.accesskey}' | base64 -d)" \
  --from-literal=secretkey="$(kubectl get secret my-minio-cred -n approach -o jsonpath='{.data.secretkey}' | base64 -d)"

kubectl get secret my-minio-cred -n adient-matchmaking     # check that it exists
```

If you may not read secrets in `approach`, ask the cluster administrator for the MinIO login and
use `--from-literal=accesskey=<minio user> --from-literal=secretkey=<minio password>` instead.

## 3. Deploy

```bash
kubectl apply -f deploy/
kubectl rollout status deployment/adient-kg-graphdb -n adient-matchmaking     # waits until the KG is loaded
```

## 4. Run an order

```bash
argo submit -n adient-matchmaking --from workflowtemplate/adient-matchmaking-workflow \
  -p requirement_model="$(cat example/rm.json)" --watch

argo logs -n adient-matchmaking @latest                         # shows the selected sites
```

The result is saved in MinIO as `my-bucket/adient/<workflow name>/solution.json`, next to
`subgraph.json` and `model.json`. If no combination of sites satisfies the order, the workflow still
succeeds and the solution contains `"feasible": false`.

## Common changes

- **Use a GraphDB that runs elsewhere:** set `GRAPHDB_URL` and do not deploy `graphdb.yaml`. If it needs a login:
  `kubectl create secret generic adient-graphdb-cred -n adient-matchmaking --from-literal=GRAPHDB_USER=<user> --from-literal=GRAPHDB_PASSWORD=<password>`
- **Change a setting:** edit `deploy/config.yaml` and run `kubectl apply -f deploy/config.yaml`. The next run uses it.
- **Change the code:** build with a new tag (`sh build-images.sh 1.0.1`), set that tag in `deploy/*.yaml` and apply again.
- **Change the KG data (.ttl):** build with a new tag and set it as above, then recreate GraphDB. This deletes the stored KG and loads the new file:
  `kubectl delete -f deploy/graphdb.yaml && kubectl apply -f deploy/graphdb.yaml`
- **Open GraphDB in the browser:** `kubectl port-forward -n adient-matchmaking svc/adient-kg-graphdb 7202:7202`, then http://localhost:7202

