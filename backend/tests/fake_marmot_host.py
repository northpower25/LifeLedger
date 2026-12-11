"""Protocol-compatible stand-in for lifeledger-marmot-host, used by API tests.

Two instances share one JSONL "bus" file (FAKE_MARMOT_BUS) to emulate a relay.
It performs no cryptography and exists only to exercise the Python bridge,
API and sync logic; the real host is tested in backend/marmot-host/tests.
"""

import json
import os
import sys
import uuid
from pathlib import Path

bus = Path(os.environ["FAKE_MARMOT_BUS"])
home: Path | None = None
group = "ab" * 16


def state_path() -> Path:
    return home / "identity.json"  # type: ignore[operator]


def load() -> dict:
    return json.loads(state_path().read_text()) if state_path().exists() else {}


def messages() -> list[dict]:
    return [json.loads(line) for line in bus.read_text().splitlines()] if bus.exists() else []


def handle(cmd: str, args: dict):
    global home
    if cmd == "init":
        home = Path(args["home"])
        home.mkdir(parents=True, exist_ok=True)
        return {"started": True}
    if cmd == "relay.probe":
        return {"results": [
            {"url": url, "status": "offline" if "down" in url else "connected",
             **({"error": "refused"} if "down" in url else {"latency_ms": 12})}
            for url in args["relays"]
        ]}
    state = load()
    if cmd == "status":
        return {"identity": "npub" in state, "npub": state.get("npub"), "relays": []}
    if cmd in {"identity.create", "identity.import_nip49"} and "npub" in state:
        raise_error("identity_exists")
    if cmd == "identity.create":
        state = {"npub": "npub1" + uuid.uuid4().hex[:40], "nsec": "nsec1" + uuid.uuid4().hex[:40]}
        state_path().write_text(json.dumps(state))
        return {"npub": state["npub"]}
    if cmd == "identity.import_nip49":
        encrypted = args["encrypted"]
        prefix, npub, nsec, passphrase = encrypted.split(":")
        if prefix != "ncryptsec1fake" or passphrase != args["passphrase"]:
            raise_error("invalid_encrypted_identity")
        state_path().write_text(json.dumps({"npub": npub, "nsec": nsec}))
        return {"npub": npub}
    if cmd == "identity.export_nip49":
        return {"ncryptsec": f"ncryptsec1fake:{state['npub']}:{state['nsec']}:{args['passphrase']}"}
    if cmd == "identity.reveal_nsec":
        return {"nsec": state["nsec"]}
    if cmd == "sync.ensure_group":
        with bus.open("a") as handle_:
            handle_.write(json.dumps({"group": group}) + "\n")
        return {"group_id_hex": group, "created": True}
    if cmd == "sync.find_group":
        found = any("group" in m for m in messages())
        return {"group_id_hex": group if found else None}
    if cmd == "sync.send":
        if os.environ.get("FAKE_MARMOT_FAIL_SEND") == "1":
            return {"published": 0, "message_ids": []}
        with bus.open("a") as handle_:
            handle_.write(json.dumps({"from": str(home), "plaintext": args["payload"]}) + "\n")
        return {"published": 1, "message_ids": ["x"]}
    if cmd == "sync.poll":
        out = []
        for index, message in enumerate(messages(), start=1):
            if "plaintext" in message and index > args.get("after", 0):
                out.append({
                    "insert_order": index, "plaintext": message["plaintext"], "kind": 9,
                    "direction": "sent" if message["from"] == str(home) else "received",
                })
        return {"messages": out}
    if cmd.startswith("device."):
        return {"new_device": None, "prompts": [], "device_group_stalled": False, "devices": [], "leftover_chats": 0}
    raise_error("unknown_command")


class HostFailure(Exception):
    def __init__(self, code: str):
        self.code = code


def raise_error(code: str):
    raise HostFailure(code)


for line in sys.stdin:
    request = json.loads(line)
    if request["cmd"] == "shutdown":
        print(json.dumps({"id": request["id"], "ok": True, "result": {}}), flush=True)
        break
    try:
        result = handle(request["cmd"], request.get("args") or {})
        print(json.dumps({"id": request["id"], "ok": True, "result": result}), flush=True)
    except HostFailure as failure:
        print(json.dumps({"id": request["id"], "ok": False, "error": failure.code, "message": ""}), flush=True)
