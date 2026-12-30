"""Only a paused call may create a review ticket; no real staff contacted."""


def enqueue(repo, desk, customer, call_id, reason):
    if not desk.state(call_id)["paused"]:
        from voxpilot.db.repositories import StoreError

        raise StoreError(409, "NOT_PAUSED", "Pause the call before staff review.")
    return repo.handoff(customer, call_id, reason)
