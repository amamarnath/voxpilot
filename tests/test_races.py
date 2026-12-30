from concurrent.futures import ThreadPoolExecutor

from voxpilot.db.repositories import Repository, StoreError
from voxpilot.db.session import Store
from voxpilot.desk import Desk


def test_one_owned_call_and_one_ticket_claim(tmp_path):
    path = tmp_path / "durable.sqlite"
    desk = Desk(path)
    store = Store(path)
    store.init()
    repo = Repository(store)
    repo.seed()
    with ThreadPoolExecutor(max_workers=2) as pool:
        ids = list(pool.map(lambda _: desk.create_owned("customer-a")["call_id"], range(2)))
        assert ids[0] == ids[1]
        desk.send(ids[0], "staff", 0, "staff")
        ticket = repo.handoff("customer-a", ids[0], "explicit")

        def claim(actor):
            try:
                return repo.transition(ticket["id"], actor, 0, "claim")["state"]
            except StoreError:
                return "conflict"

        assert sorted(pool.map(claim, ["operator-a", "operator-b"])) == ["claimed", "conflict"]
    store.close()
