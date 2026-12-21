"""
Formal Models Engine: turn the intent-satisfying subgraph into the matchmaking model.

Input : the subgraph (JSON) from the Query Generation Module
Output: the matchmaking model (JSON) solved by teh Planning and Scheduling Manager

The matchmaking model
---------------------
    stages   : the MSC chain, a tree (e.g. PC4 <- PC3, PC5, PC6 and PC3 <- PC1, PC2)
    sites    : candidate sites for every stage
    arcs     : candidate routes; arc u -> s means "site u supplies its stage's product to site s",
               either to a site of the next stage or to a site of the same stage (forwarding)
    complete producers : sites that no KG route delivers to; they make their product by themselves
    cost     : every arc gets one cost number, a weighted sum of its normalised
               transport cost, lead time and current load (avgDailyDemand)

    Decision : pick the sites and arcs that deliver the ordered product
    Rules    : - exactly one site delivers the ordered product (root stage)
               - a chosen site either produces (one supplier for each input stage) or
                 forwards (receives the product ready-made from a site of the same stage)
               - a complete producer needs no supplier (e.g. site 220 makes full structures)
               - a stage may get several sites, or none if a complete producer covers it
    Goal     : minimise the sum of the costs of the chosen arcs

Configuration (environment variables):
    SUBGRAPH_FILE          input subgraph                          default /data/subgraph.json
    MODEL_FILE             output matchmaking model                default /data/model.json
    WEIGHT_TRANSPORT_COST  weight of the transport cost            default 0.4
    WEIGHT_LEAD_TIME       weight of the lead time                 default 0.4
    WEIGHT_LOAD            weight of the lane load (avgDailyDemand) default 0.2
"""
import json
import os
from pathlib import Path

SUBGRAPH_FILE = os.getenv("SUBGRAPH_FILE", "/data/subgraph.json")
MODEL_FILE = os.getenv("MODEL_FILE", "/data/model.json")

# How much each criterion counts (they should add up to 1)
WEIGHTS = {
    "approxTransportCostFullTruck": float(os.getenv("WEIGHT_TRANSPORT_COST", "0.4")),  # money
    "leadTimeDays": float(os.getenv("WEIGHT_LEAD_TIME", "0.4")),                       # speed
    "avgDailyDemand": float(os.getenv("WEIGHT_LOAD", "0.2")),                          # avoid busy lanes
}


def arc_cost(route, largest):
    """Weighted sum of the route's criteria, each scaled to 0..1."""
    return sum(weight * route[c] / largest[c] for c, weight in WEIGHTS.items() if largest[c] > 0)


def build_model(subgraph):
    routes = subgraph["routes"]
    largest = {c: max((r[c] for r in routes), default=0) for c in WEIGHTS}

    arcs = [{
        "route": r["route"],
        "from": r["from"],
        "to": r["to"],
        "fromStage": r["fromStage"],
        "toStage": r["toStage"],
        "leadTimeDays": r["leadTimeDays"],
        "cost": round(arc_cost(r, largest), 4),
    } for r in routes]

    stages = {name: {"name": s["name"], "output": s["output"], "inputs": s["inputs"], "sites": sorted(s["sites"])}
              for name, s in subgraph["stages"].items()}

    complete_producers = sorted({site for s in subgraph["stages"].values()
                                 for site, data in s["sites"].items() if not data["suppliedInKG"]})

    return {
        "orderId": subgraph["orderId"],
        "product": subgraph["product"],
        "rootStage": subgraph["rootStage"],
        "weights": WEIGHTS,
        "stages": stages,
        "completeProducers": complete_producers,
        "arcs": arcs,
    }


if __name__ == "__main__":
    subgraph = json.loads(Path(SUBGRAPH_FILE).read_text())

    model = build_model(subgraph)
    Path(MODEL_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(MODEL_FILE).write_text(json.dumps(model, indent=2))

    print(f"weights: {WEIGHTS}")
    print(f"{len(model['stages'])} stages, {len(model['arcs'])} arcs  ->  {MODEL_FILE}")
