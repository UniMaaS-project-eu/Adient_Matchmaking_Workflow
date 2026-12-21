"""
Planning and Scheduling Manager: solve the matchmaking model.

Input : the matchmaking model (JSON) from the Formal Models Engine
Output: the solution (JSON): the site(s) chosen for every stage of the MSC and the routes used

How it solves
-------------
Work backwards from the ordered product. A site s of a stage can have the stage's product
ready in one of two ways:

    produce : s makes it, with one supplier for each input stage of the stage
              cost = sum over the input stages:  min over the arcs u -> s:  arc cost + cost(u)
    forward : s receives it ready-made from another site u of the same stage (e.g. 11 -> 33)
              cost = min over the arcs u -> s within the stage:  arc cost + cost(u)

    cost(s) = 0 if s is a complete producer (no KG route delivers to s: e.g. site 220,
              and all stamping, mechanism, foam and trim sites)
    cost(s) = min(produce, forward) otherwise; impossible if neither way is possible.

Then the site of the root stage with the lowest cost is chosen, together with the sites
and routes that produced that cost. Because the MSC is a tree and forwarding never needs
to go round in a loop, this is the optimum. A stage can get several sites (one producing,
others forwarding), or none (when a complete producer makes the later product).

Configuration (environment variables):
    MODEL_FILE     input matchmaking model    default /data/model.json
    SOLUTION_FILE  output solution            default /data/solution.json
"""
import json
import os
from pathlib import Path

MODEL_FILE = os.getenv("MODEL_FILE", "/data/model.json")
SOLUTION_FILE = os.getenv("SOLUTION_FILE", "/data/solution.json")


def arcs_into(model, site, from_stage):
    """The arcs that bring `from_stage`'s product to `site`."""
    return [a for a in model["arcs"] if a["to"] == site and a["fromStage"] == from_stage]


def cheapest(plans):
    """The plan with the lowest cost, or None if there is no plan."""
    plans = [p for p in plans if p is not None]
    return min(plans, key=lambda p: p[0]) if plans else None


def via(model, arc, visited=frozenset()):
    """The cheapest plan that ends with `arc`: the supplier's own plan plus the arc."""
    supplier = best_plan(model, arc["fromStage"], arc["from"], visited)
    if supplier is None:
        return None
    cost, sites, arcs = supplier
    return arc["cost"] + cost, sites, [arc] + arcs


def produce(model, stage, site):
    """`site` makes the product itself: it needs one supplier for every input stage."""
    total, sites, arcs = 0.0, [(stage, site, "produces")], []
    for input_stage in model["stages"][stage]["inputs"]:
        supplier = cheapest(via(model, arc) for arc in arcs_into(model, site, input_stage))
        if supplier is None:
            return None  # no feasible supplier for this input
        total += supplier[0]
        sites += supplier[1]
        arcs += supplier[2]
    return total, sites, arcs


def forward(model, stage, site, arc, visited):
    """`site` receives the product ready-made from another site of the same stage."""
    plan = via(model, arc, visited)
    if plan is None:
        return None
    cost, sites, arcs = plan
    return cost, [(stage, site, "forwards")] + sites, arcs


def best_plan(model, stage, site, visited=frozenset()):
    """Cheapest way to have `stage`'s product ready at `site`.

    Returns (cost, [(stage, site, role)], [arcs]) or None if it is impossible."""
    if site in visited:
        return None  # forwarding must not go round in a loop
    if site in model["completeProducers"]:
        return 0.0, [(stage, site, "produces")], []

    visited = visited | {site}
    options = [produce(model, stage, site)]
    options += [forward(model, stage, site, arc, visited) for arc in arcs_into(model, site, stage)]
    return cheapest(options)


def solve(model):
    root = model["rootStage"]
    plans = [best_plan(model, root, site) for site in model["stages"][root]["sites"]]
    plans = sorted((p for p in plans if p is not None), key=lambda p: p[0])

    if not plans:
        return {"orderId": model["orderId"], "feasible": False,
                "reason": "no chain of sites and routes satisfies the intent"}

    cost, sites, arcs = plans[0]

    selection = {}
    for stage, info in model["stages"].items():
        selection[info["name"]] = {
            "stage": stage,
            "product": info["output"],
            "sites": [{"site": site, "role": role} for s, site, role in sites if s == stage],
        }

    return {
        "orderId": model["orderId"],
        "feasible": True,
        "objective": round(cost, 4),
        "selection": selection,
        "routes": [{k: a[k] for k in ("route", "from", "to", "leadTimeDays", "cost")} for a in arcs],
        "alternatives": [{"rootSite": p[1][0][1], "objective": round(p[0], 4)} for p in plans[1:]],
    }


if __name__ == "__main__":
    model = json.loads(Path(MODEL_FILE).read_text())

    solution = solve(model)
    Path(SOLUTION_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(SOLUTION_FILE).write_text(json.dumps(solution, indent=2))

    if solution["feasible"]:
        for name, s in solution["selection"].items():
            chosen = ", ".join(f"{x['site']} ({x['role']})" for x in s["sites"]) or "not needed"
            print(f"{name} ({s['product']}): {chosen}")
        print(f"objective {solution['objective']}  ->  {SOLUTION_FILE}")
    else:
        print(f"infeasible: {solution['reason']}")
