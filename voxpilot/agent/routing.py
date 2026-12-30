def branch(state):
    action = state["command"]["action"]
    if action == "yes":
        return "confirm"
    if action == "slot":
        return "propose"
    if action == "staff":
        return "staff"
    return "clarify"
