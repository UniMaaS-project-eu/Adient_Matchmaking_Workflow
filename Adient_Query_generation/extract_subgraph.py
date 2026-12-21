"""
Query Generation Module: extract the intent-satisfying subgraph from the Adient KG.

Input : the Requirement Model (RM) produced by the chatbot (JSON file).
Output: the intent-satisfying subgraph (JSON file) with
          - stages : the MSC chain (process configurations) that makes the ordered product,
                     each with the sites that perform it AND satisfy the RM site constraints
          - routes : the logistic routes that connect a site of one stage to a site of the
                     next stage, or two sites of the same stage, AND satisfy the RM route constraints
Every site is also marked with suppliedInKG: false if no KG route delivers to it at all.
The KG is queried with SPARQL on a GraphDB repository.

Configuration (environment variables):
    GRAPHDB_URL         GraphDB base URL                 default http://localhost:7202
    GRAPHDB_REPOSITORY  repository id                    default adient
    GRAPHDB_USER        user, if security is enabled     default (none)
    GRAPHDB_PASSWORD    password                         default (none)
    RM_FILE             input Requirement Model          default /data/rm.json
    SUBGRAPH_FILE       output subgraph                  default /data/subgraph.json

How the RM constraints are applied (only the fields that are not null are used):
    site constraints  - an entry with "performs" applies only to the stage running that process;
                        an entry without "performs" applies to every stage.
                        A site must satisfy all entries that apply to its stage.
    route constraints - text fields must be equal, capacities are minimums (>=),
                        distance / lead time / cost / q-days are maximums (<=).
"""
import json
import os
from pathlib import Path

import requests

GRAPHDB_URL = os.getenv("GRAPHDB_URL", "http://localhost:7202")
GRAPHDB_REPOSITORY = os.getenv("GRAPHDB_REPOSITORY", "adient")
GRAPHDB_USER = os.getenv("GRAPHDB_USER")
GRAPHDB_PASSWORD = os.getenv("GRAPHDB_PASSWORD")
RM_FILE = os.getenv("RM_FILE", "/data/rm.json")
SUBGRAPH_FILE = os.getenv("SUBGRAPH_FILE", "/data/subgraph.json")

SPARQL_ENDPOINT = f"{GRAPHDB_URL.rstrip('/')}/repositories/{GRAPHDB_REPOSITORY}"

PREFIXES = """
PREFIX sc: <http://unimaas-project.eu/MSCOntology#>
PREFIX ad: <http://unimaas-project.eu/MSCOntology/data/adient/>
"""

# RM product name -> product in the KG
PRODUCTS = {
    "Metal Stamping": "product_metal_stampings",
    "Metal Mechanism": "product_metal_mechanisms",
    "Metal Structure": "product_metal_structures",
    "Final Seat": "product_full_seats",
}

SITE_FIELDS = ["country", "entity", "productionRate", "siteType", "tier", "latitude", "longitude"]

# RM route field -> how the KG value is compared with the RM value
ROUTE_FIELDS = {
    "routeId": "=",
    "freightMode": "=",
    "emptyTruckCap": ">=",
    "fullTruckCap": ">=",
    "transportDistance": "<=",
    "leadTimeDays": "<=",
    "approxTransportCostFullTruck": "<=",
    "qDaysBetweenReceivingsForFTLs": "<=",
    "qDaysBetweenEmptyReturnsFTLs": "<=",
}
# Extra route data passed on to the formal model
ROUTE_EXTRA = ["avgDailyDemand", "maxDailyDemand", "fullRatio"]


# ----------------------------------------------------------------------------- helpers
def short(uri):
    """http://.../adient/site_33  ->  site_33"""
    return str(uri).split("/")[-1]


def site_name(value):
    """RM site reference ("33", 33 or "site_33")  ->  site_33"""
    value = str(value)
    return value if value.startswith("site_") else f"site_{value}"


def text(value):
    """A safely quoted SPARQL string literal."""
    return json.dumps(str(value))


def same_text(var, value):
    return f"FILTER(lcase(str(?{var})) = lcase({text(value)}))"


def to_python(binding):
    """One SPARQL JSON result value -> int, float or str."""
    datatype = binding.get("datatype", "").split("#")[-1]
    if datatype in ("integer", "int", "long", "short"):
        return int(binding["value"])
    if datatype in ("decimal", "double", "float"):
        return float(binding["value"])
    if datatype == "boolean":
        return binding["value"] == "true"
    return binding["value"]


def run(query):
    """Run a SPARQL SELECT on GraphDB; return the rows as {variable: python value}."""
    auth = (GRAPHDB_USER, GRAPHDB_PASSWORD) if GRAPHDB_USER else None
    response = requests.post(
        SPARQL_ENDPOINT,
        data={"query": PREFIXES + query},
        headers={"Accept": "application/sparql-results+json"},
        auth=auth,
        timeout=60,
    )
    response.raise_for_status()
    rows = response.json()["results"]["bindings"]
    return [{var: to_python(value) for var, value in row.items()} for row in rows]


# ----------------------------------------------------------------------------- queries
def get_msc_chain(product):
    """All process configurations needed to make `product`, with their inputs."""
    rows = run(f"""
        SELECT ?stage ?name ?process ?processName ?output ?input WHERE {{
            ?root  sc:hasOutput ad:{product} .
            ?root  sc:hasPreviousStep* ?stage .
            ?stage sc:name ?name ;
                   sc:requiresProcess ?process ;
                   sc:hasOutput ?output .
            ?process sc:name ?processName .
            OPTIONAL {{ ?stage sc:hasPreviousStep ?input }}
        }} ORDER BY ?name ?input""")
    stages = {}
    for r in rows:
        stage = stages.setdefault(short(r["stage"]), {
            "name": r["name"],
            "process": short(r["process"]),
            "processName": r["processName"],
            "output": short(r["output"]),
            "inputs": [],
            "sites": {},
        })
        if "input" in r:
            stage["inputs"].append(short(r["input"]))
    root = next(s for s, st in stages.items() if st["output"] == product)
    return root, stages


def site_filters(stage, site_constraints):
    """SPARQL FILTERs for the RM site constraints that apply to this stage."""
    filters = []
    for c in site_constraints:
        performs = c.get("performs")
        if performs and performs.lower() not in (stage["process"].lower(), stage["processName"].lower()):
            continue  # this entry is about another stage
        if c.get("id") is not None:
            filters.append(f"FILTER(?site = ad:{site_name(c['id'])})")
        for field in SITE_FIELDS:
            if c.get(field) is not None:
                filters.append(same_text(field, c[field]))
    return filters


def get_sites(stage, site_constraints):
    """Sites that perform the stage's process and satisfy the site constraints."""
    optional = "\n".join(f"OPTIONAL {{ ?site sc:{f} ?{f} }}" for f in SITE_FIELDS)
    filters = "\n".join(site_filters(stage, site_constraints))
    rows = run(f"""
        SELECT ?site {' '.join('?' + f for f in SITE_FIELDS)} ?suppliedInKG WHERE {{
            ?site sc:performs ad:{stage['process']} .
            {optional}
            {filters}
            BIND(EXISTS {{ ?anyRoute sc:hasEndingPoint ?site }} AS ?suppliedInKG)
        }} ORDER BY ?site""")
    return {short(r.pop("site")): r for r in rows}


def route_filters(route_constraints):
    """SPARQL FILTERs for the RM route constraints."""
    filters = []
    for field, op in ROUTE_FIELDS.items():
        value = route_constraints.get(field)
        if value is None:
            continue
        if op == "=":
            filters.append(same_text(field, value))
        else:
            filters.append(f"FILTER(?{field} {op} {float(value)})")
    if route_constraints.get("hasStartingPoint") is not None:
        filters.append(f"FILTER(?from = ad:{site_name(route_constraints['hasStartingPoint'])})")
    if route_constraints.get("hasEndingPoint") is not None:
        filters.append(f"FILTER(?to = ad:{site_name(route_constraints['hasEndingPoint'])})")
    return filters


def get_routes(route_constraints):
    """All logistic routes that satisfy the route constraints."""
    fields = list(ROUTE_FIELDS) + ROUTE_EXTRA
    patterns = "\n".join(f"?route sc:{f} ?{f} ." for f in fields)
    filters = "\n".join(route_filters(route_constraints))
    rows = run(f"""
        SELECT ?route ?from ?to {' '.join('?' + f for f in fields)} WHERE {{
            ?route a sc:LogisticRoute ;
                   sc:hasStartingPoint ?from ;
                   sc:hasEndingPoint ?to .
            {patterns}
            {filters}
        }} ORDER BY ?route""")
    for r in rows:
        r["route"], r["from"], r["to"] = short(r["route"]), short(r["from"]), short(r["to"])
    return rows


# ----------------------------------------------------------------------------- main
def extract_subgraph(rm):
    product = PRODUCTS[rm["orderProperties"]["product"]]
    constraints = rm.get("intent", {}).get("constraints", {})
    site_constraints = constraints.get("site") or []
    route_constraints = constraints.get("logisticRoute") or {}

    # 1. the MSC chain for the ordered product
    root, stages = get_msc_chain(product)

    # 2. the sites of every stage that satisfy the intent
    for stage in stages.values():
        stage["sites"] = get_sites(stage, site_constraints)

    # 3. the routes that satisfy the intent and link a supplying stage to the stage it feeds,
    #    or two sites of the same stage (forwarding, e.g. structures 11 -> 33)
    routes = []
    for route in get_routes(route_constraints):
        for to_stage, stage in stages.items():
            for from_stage in stage["inputs"] + [to_stage]:
                if route["from"] in stages[from_stage]["sites"] and route["to"] in stage["sites"]:
                    routes.append({**route, "fromStage": from_stage, "toStage": to_stage})

    return {
        "orderId": rm.get("orderId"),
        "product": product,
        "rootStage": root,
        "stages": stages,
        "routes": routes,
    }


if __name__ == "__main__":
    print(f"KG: {SPARQL_ENDPOINT}")
    rm = json.loads(Path(RM_FILE).read_text())

    subgraph = extract_subgraph(rm)
    Path(SUBGRAPH_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(SUBGRAPH_FILE).write_text(json.dumps(subgraph, indent=2))

    for stage in subgraph["stages"].values():
        print(f"{stage['name']} ({stage['output']}): {sorted(stage['sites'])}")
    print(f"{len(subgraph['routes'])} routes  ->  {SUBGRAPH_FILE}")
