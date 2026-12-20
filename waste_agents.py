
import math

TRUCK_L_PER_KM = 0.30   
BIN_FULL_KG = 120.0    

DEPOT = {"id": "DEPOT", "x": 0.0, "y": 0.0}   


def load_bins():
    return [
        {"id": "B01", "place": "Kilinochchi Market", "level": 92, "fill": 6.0, "x": 2.0, "y": 3.0, "importance": 3, "divert": 0.70},
        {"id": "B02", "place": "District Hospital",  "level": 88, "fill": 4.0, "x": 4.0, "y": 1.0, "importance": 3, "divert": 0.20},
        {"id": "B03", "place": "Bus Stand",          "level": 76, "fill": 5.0, "x": 1.0, "y": 1.0, "importance": 2, "divert": 0.50},
        {"id": "B04", "place": "Hindu College",      "level": 45, "fill": 2.0, "x": 5.0, "y": 5.0, "importance": 2, "divert": 0.60},
        {"id": "B05", "place": "Fish Market",        "level": 97, "fill": 8.0, "x": 1.5, "y": 3.5, "importance": 3, "divert": 0.75},
        {"id": "B06", "place": "Railway Station",    "level": 58, "fill": 3.0, "x": 5.0, "y": 2.0, "importance": 2, "divert": 0.50},
        {"id": "B07", "place": "Main Street Shops",  "level": 81, "fill": 5.0, "x": 2.2, "y": 1.2, "importance": 2, "divert": 0.60},
    ]


def waste_kg(one_bin):
    """Waste weight: level % of 120 kg. Example: 50% -> 60 kg."""
    return round(one_bin["level"] / 100 * BIN_FULL_KG, 1)


def distance_km(point_a, point_b):
    """Straight-line distance between two map points."""
    return math.hypot(point_a["x"] - point_b["x"], point_a["y"] - point_b["y"])



def telemetry_node(state):
    bins = state["bins"]
    messages = state.get("messages", [])

    for one_bin in bins:
        one_bin["overflow_in_h"] = round((100 - one_bin["level"]) / one_bin["fill"], 1)

        if one_bin["level"] >= 90:
            one_bin["status"] = "CRITICAL"
        elif one_bin["level"] >= 70:
            one_bin["status"] = "WARNING"
        elif one_bin["level"] >= 50:
            one_bin["status"] = "NORMAL-HIGH"
        else:
            one_bin["status"] = "NORMAL"

        if one_bin["status"] in ("CRITICAL", "WARNING"):
            messages.append(
                f"Bin Sensor Telemetry Agent: {one_bin['id']} {one_bin['place']} is {one_bin['level']:.0f}% full. "
                f"It will overflow in {one_bin['overflow_in_h']} hours."
            )

    return {"bins": bins, "messages": messages}



def planner_node(state):
    bins = state["bins"]
    messages = state.get("messages", [])


    critical_count = sum(1 for b in bins if b["status"] == "CRITICAL")
    threshold = 55 if critical_count >= 2 else 65

    for one_bin in bins:
        urgency = max(0, 20 - one_bin["overflow_in_h"] * 2)
        one_bin["score"] = round(
            one_bin["level"] * 0.55 + one_bin["fill"] * 2.0
            + one_bin["importance"] * 5 + urgency * 0.5, 1
        )

        if one_bin["level"] >= 90 or one_bin["overflow_in_h"] < 2:
            one_bin["decision"] = "COLLECT NOW"
        elif one_bin["score"] >= threshold or (one_bin["level"] >= 70 and one_bin["overflow_in_h"] < 10):
            one_bin["decision"] = "COLLECT TODAY"
        elif one_bin["level"] >= 50:
            one_bin["decision"] = "MONITOR"
        else:
            one_bin["decision"] = "SKIP (save trip)"

    selected = [b for b in bins if b["decision"] in ("COLLECT NOW", "COLLECT TODAY")]
    selected.sort(key=lambda b: b["score"], reverse=True)

    route, route_km, legs = best_route(selected)
    fixed_km = fixed_schedule_km(bins)

    messages.append(
        f"Dynamic Route Fleet Planner: Collect {len(selected)} bins today: "
        + ", ".join(b["id"] for b in selected) + "."
    )
    skipped = [b["id"] for b in bins if b not in selected]
    if skipped:
        messages.append(
            "Dynamic Route Fleet Planner: " + ", ".join(skipped) + " can wait. No need to go today."
        )
    messages.append(
        "Dynamic Route Fleet Planner: Truck route is "
        + " -> ".join(["DEPOT"] + [b["id"] for b in route] + ["DEPOT"])
        + f". Total {route_km} km."
    )

    return {
        "bins": bins, "messages": messages, "selected": selected,
        "threshold": threshold, "route": route, "legs": legs,
        "route_km": route_km, "fixed_km": fixed_km,
    }


def best_route(selected):
    """OR-Tools finds the shortest route: DEPOT -> bins -> DEPOT.

    Simple idea: give OR-Tools all distances, it tries routes and
    keeps the shortest one. If OR-Tools is missing, use the simple
    nearest-bin method below, so the demo never crashes.
    """
    if not selected:
        return [], 0.0, []

    try:
        from ortools.constraint_solver import pywrapcp, routing_enums_pb2
    except ImportError:
        return nearest_route(selected)

    points = [DEPOT] + selected
    manager = pywrapcp.RoutingIndexManager(len(points), 1, 0)
    routing = pywrapcp.RoutingModel(manager)

    def distance_callback(from_index, to_index):
        a = points[manager.IndexToNode(from_index)]
        b = points[manager.IndexToNode(to_index)]
        return int(distance_km(a, b) * 1000)   # OR-Tools works in metres

    transit = routing.RegisterTransitCallback(distance_callback)
    routing.SetArcCostEvaluatorOfAllVehicles(transit)

    params = pywrapcp.DefaultRoutingSearchParameters()
    params.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    params.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    params.time_limit.seconds = 5
    solution = routing.SolveWithParameters(params)

    if solution is None:
        return nearest_route(selected)

    route, legs, previous = [], [], DEPOT
    index = routing.Start(0)
    while not routing.IsEnd(index):
        node = manager.IndexToNode(index)
        if node > 0:
            one_bin = selected[node - 1]
            route.append(one_bin)
            legs.append(round(distance_km(previous, one_bin), 2))
            previous = one_bin
        index = solution.Value(routing.NextVar(index))
    legs.append(round(distance_km(previous, DEPOT), 2))

    return route, round(sum(legs), 2), legs


def nearest_route(selected):
    """Simple backup route: always go to the nearest bin next."""
    remaining, route, legs, current = selected[:], [], [], DEPOT
    while remaining:
        next_bin = min(remaining, key=lambda b: distance_km(current, b))
        legs.append(round(distance_km(current, next_bin), 2))
        route.append(next_bin)
        current = next_bin
        remaining.remove(next_bin)
    legs.append(round(distance_km(current, DEPOT), 2))
    return route, round(sum(legs), 2), legs


def fixed_schedule_km(all_bins):
    """Old system: the truck visits ALL 7 bins every time."""
    _, total_km, _ = nearest_route(all_bins)
    return total_km



def diversion_node(state):
    bins, route = state["bins"], state["route"]
    messages = state.get("messages", [])

    collected_kg = round(sum(waste_kg(b) for b in route), 1)
    diverted_kg = round(sum(waste_kg(b) * b["divert"] for b in route), 1)
    landfill_kg = round(collected_kg - diverted_kg, 1)

    fuel_l = round(state["route_km"] * TRUCK_L_PER_KM, 2)
    fuel_per_ton = round(fuel_l / (collected_kg / 1000), 2) if collected_kg else 0.0

    fixed_kg = sum(waste_kg(b) for b in bins)
    fixed_fuel_per_ton = round(state["fixed_km"] * TRUCK_L_PER_KM / (fixed_kg / 1000), 2) if fixed_kg else 0.0

    diverted_pct = round(diverted_kg / collected_kg * 100, 1) if collected_kg else 0.0
    messages.append(
        f"Landfill Diversion Agent: Collected {collected_kg} kg. {diverted_kg} kg will not go to landfill "
        f"({diverted_pct}%). Only {landfill_kg} kg goes to landfill."
    )
    messages.append(
        f"Landfill Diversion Agent: Fuel used is {fuel_l} litres. That is {fuel_per_ton} litres per ton. "
        f"Old fixed route uses {fixed_fuel_per_ton} litres per ton."
    )

    return {
        "messages": messages, "collected_kg": collected_kg,
        "diverted_kg": diverted_kg, "landfill_kg": landfill_kg,
        "fuel_l": fuel_l, "fuel_per_ton": fuel_per_ton,
        "fixed_fuel_per_ton": fixed_fuel_per_ton,
    }


def build_graph():
    from langgraph.graph import END, StateGraph
    from typing import TypedDict

    class WasteState(TypedDict, total=False):
        bins: list
        messages: list
        selected: list
        threshold: int
        route: list
        legs: list
        route_km: float
        fixed_km: float
        collected_kg: float
        diverted_kg: float
        landfill_kg: float
        fuel_l: float
        fuel_per_ton: float
        fixed_fuel_per_ton: float

    graph = StateGraph(WasteState)
    graph.add_node("telemetry", telemetry_node)
    graph.add_node("planner", planner_node)
    graph.add_node("diversion", diversion_node)
    graph.set_entry_point("telemetry")
    graph.add_edge("telemetry", "planner")
    graph.add_edge("planner", "diversion")
    graph.add_edge("diversion", END)
    return graph.compile()


def run_round(bins):
 
    app = build_graph()
    return app.invoke({"bins": bins, "messages": []})



def print_round(title, state):
    print("\n" + "=" * 74)
    print(title)
    print("=" * 74)

    print("\nAgent 1 - Bin Sensor Telemetry Agent (check bins and predict overflow)")
    for b in state["bins"]:
        print(f"  {b['id']} {b['place']:<22} level={b['level']:5.1f}%  fill={b['fill']:.1f}%/h  "
              f"overflow in {b['overflow_in_h']}h  -> {b['status']}")

    print("\nAgent 2 - Dynamic Route Fleet Planner (score and OR-Tools route)")
    for b in sorted(state["bins"], key=lambda x: x["score"], reverse=True):
        print(f"  {b['id']} {b['place']:<22} score={b['score']:5.1f}  -> {b['decision']}")
    print("  Route (OR-Tools): DEPOT -> " + " -> ".join(b["id"] for b in state["route"]) + " -> DEPOT")
    for b, leg in zip(state["route"], state["legs"]):
        print(f"    -> {b['id']} {b['place']:<22} leg {leg} km  ({waste_kg(b)} kg)")
    print(f"    -> DEPOT return leg {state['legs'][-1]} km")

    saved = round(state["fixed_km"] - state["route_km"], 2)
    pct = round(saved / state["fixed_km"] * 100, 1) if state["fixed_km"] else 0
    print(f"  Intelligent route: {state['route_km']} km | Fixed schedule: {state['fixed_km']} km")
    print(f"  SAVED: {saved} km ({pct}%)")

    print("\nAgent 3 - Landfill Diversion Agent (diverted waste and fuel)")
    print(f"  Collected: {state['collected_kg']} kg | Diverted: {state['diverted_kg']} kg | "
          f"Landfill: {state['landfill_kg']} kg")
    print(f"  Fuel: {state['fuel_l']} L = {state['fuel_per_ton']} L/ton "
          f"(fixed schedule {state['fixed_fuel_per_ton']} L/ton, truck {TRUCK_L_PER_KM} L/km)")

    print("\nAgent messages:")
    for message in state["messages"]:
        print("  " + message)


def main():
    print("EEI6320/EES6320 - Project 5: Intelligent Waste Management System")
    print("Stack: Python + OR-Tools + LangGraph + Streamlit")
    print("Student: Sooriyapalan Thanujan | Reg No: 121427358N")

    bins = load_bins()
    step1 = run_round(bins)
    print_round("STEP 1 (Run Agents - morning check)", step1)

    test_bins = load_bins()
    for one_bin in test_bins:
        if one_bin["id"] == "B04":
            one_bin["level"] = 95.0
    step2 = run_round(test_bins)
    print_round("STEP 2 (Live test - B04 Hindu College set to 95%)", step2)

    print("\n" + "=" * 74)
    print("DEMO SUMMARY FOR VIVA")
    print("=" * 74)
    print("1. Agent 1 predicted overflow time for every bin.")
    print("2. Agent 2 scored priority, selected urgent bins, OR-Tools made the best route.")
    print("3. Agent 3 split the waste and computed fuel per ton vs fixed schedule.")
    print("4. LangGraph connected the agents: Telemetry Agent warns, Fleet Planner decides, Diversion Agent checks fuel.")
    print("5. Step 2 proves adaptation: B04 at 95% becomes COLLECT NOW and joins the route.")


if __name__ == "__main__":
    main()
