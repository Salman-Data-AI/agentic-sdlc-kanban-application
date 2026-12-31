"""Manual free-only chat verification. Run from backend with python -m tests.live_chat."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from fastapi.testclient import TestClient

from app.main import create_app
from app.openrouter import OPENROUTER_MODEL

STATUS = "what's the current status of the project. Be concise in your answer."


def check(client: TestClient, prompt: str, *actions: tuple) -> None:
    expected = deepcopy(client.get("/api/board").json())
    response = client.post("/api/ai/chat", json={"message": prompt})
    response.raise_for_status()
    result = response.json()
    print(prompt, result["answer"], flush=True)
    assert result["answer"].strip()
    actual = client.get("/api/board").json()
    assert actual == result["board"]

    cards, columns = expected["cards"], expected["columns"]
    for action, name, target in actions:
        if action == "create":
            key, = [k for k, card in actual["cards"].items() if card["title"] == name]
            cards[key] = {"id": key, "title": name, "details": ""}
            columns[target]["cardIds"].append(key)
        else:
            key, = [k for k, card in cards.items() if card["title"] == name]
            if action == "edit":
                cards[key]["title"] = target
            else:
                source = next(col for col in columns if key in col["cardIds"])
                source["cardIds"].remove(key)
                columns[target]["cardIds"].insert(0, key)
    assert expected == actual, prompt
    sleep(3.2)


def run(client: TestClient) -> None:
    client.post("/api/auth/login", json={"username": "user", "password": "password"}).raise_for_status()
    for question in [STATUS] * 6 + [
        "Which tasks are in Review?",
        "List the two completed tasks.",
        "What is in Discovery?",
        "Which two cards are in Backlog?",
    ]:
        check(client, question)
    for name in ["Draft FAQ", "Test login", "Review copy"]:
        check(client, f'Create a card named "{name}" in Backlog with empty details.',
              ("create", name, 0))
    for name, new in [("Align roadmap themes", "Plan roadmap"),
                      ("Gather customer signals", "Collect feedback")]:
        check(client, f'Rename "{name}" to "{new}". Keep its details unchanged.',
              ("edit", name, new))
    for name, index, column in [
        ("Prototype analytics view", 2, "In Progress"),
        ("Design card layout", 3, "Review"),
        ("QA micro-interactions", 4, "Done"),
    ]:
        check(client, f'Move "{name}" to the top of {column}.', ("move", name, index))
    for a, b in [("Draft agenda", "Invite team"), ("Write tests", "Run tests")]:
        check(client, f'Create two cards in Backlog in this order: "{a}" and "{b}", both with empty details.',
              ("create", a, 0), ("create", b, 0))
    print("20 board checks passed. Review the printed answers for accuracy.")


if __name__ == "__main__":
    if not OPENROUTER_MODEL.endswith(":free"):
        raise SystemExit("Free model required")
    with TemporaryDirectory() as tmp:
        with TestClient(create_app(database_path=Path(tmp) / "demo.db")) as client:
            run(client)
