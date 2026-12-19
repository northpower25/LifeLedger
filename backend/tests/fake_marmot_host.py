"""Protocol-compatible stand-in for lifeledger-marmot-host, used by API tests.

Two instances share one JSONL "bus" file (FAKE_MARMOT_BUS) to emulate a relay.
It performs no cryptography and exists only to exercise the Python bridge,
API and sync logic; the real host is tested in backend/marmot-host/tests.
"""

import json
import hashlib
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
        npub = "npub1" + uuid.uuid4().hex + uuid.uuid4().hex[:23]
        state = {
            "npub": npub, "nsec": "nsec1" + uuid.uuid4().hex[:40],
            "account_id_hex": hashlib.sha256(npub.encode()).hexdigest(),
        }
        state_path().write_text(json.dumps(state))
        return {"npub": state["npub"]}
    if cmd == "identity.import_nip49":
        encrypted = args["encrypted"]
        prefix, npub, nsec, passphrase = encrypted.split(":")
        if prefix != "ncryptsec1fake" or passphrase != args["passphrase"]:
            raise_error("invalid_encrypted_identity")
        state_path().write_text(json.dumps({
            "npub": npub, "nsec": nsec,
            "account_id_hex": hashlib.sha256(npub.encode()).hexdigest(),
        }))
        return {"npub": npub}
    if cmd == "identity.export_nip49":
        return {"ncryptsec": f"ncryptsec1fake:{state['npub']}:{state['nsec']}:{args['passphrase']}"}
    if cmd == "identity.reveal_nsec":
        return {"nsec": state["nsec"]}
    if cmd == "sync.ensure_group":
        with bus.open("a") as handle_:
            handle_.write(json.dumps({"group": group}) + "\n")
        return {"group_id_hex": group, "created": True}
    if cmd == "sync.publish_key_package":
        state["key_package_published"] = True
        state_path().write_text(json.dumps(state))
        return {"published": True}
    if cmd == "sync.find_group":
        found = any("group" in m for m in messages())
        requested = args.get("group_id_hex")
        return {"group_id_hex": group if found and requested == group else None}
    if cmd == "sync.invite_member":
        if os.environ.get("FAKE_MARMOT_GROUP_UNDELIVERED") == "1":
            if not args.get("accept_undelivered"):
                raise_error("pairing_invite_relay_undelivered")
            os.environ["FAKE_MARMOT_GROUP_UNDELIVERED"] = "0"
        member = next(
            (
                json.loads(path.read_text())
                for path in Path(bus.parent).glob("**/identity.json")
                if path.is_file()
                and json.loads(path.read_text()).get("npub") == args["member_npub"]
            ),
            None,
        )
        if member is None or not member.get("key_package_published"):
            raise_error("pairing_invitee_not_ready")
        if any(
            item.get("invite")
            and item["group_id_hex"] == args["group_id_hex"]
            and item["member_npub"] == args["member_npub"]
            and item.get("accepted_by")
            for item in messages()
        ):
            return {
                "operation": {"published": False, "already_member": True},
                "member_outcomes": [{
                    "account_id_hex": state["account_id_hex"],
                    "status": "already_member",
                    "selected_device_count": 0,
                }],
                "resumed": True,
            }
        with bus.open("a") as handle_:
            handle_.write(json.dumps({
                "invite": True, "group_id_hex": args["group_id_hex"],
                "member_npub": args["member_npub"],
                "welcomer_account_id_hex": state["account_id_hex"],
                "welcomer_npub": state["npub"],
            }) + "\n")
        return {
            "operation": {"published": True},
            "member_outcomes": [{"member": args["member_npub"], "status": "selected"}],
        }
    if cmd == "sync.pending_invites":
        return {"invites": [
            {
                "group_id_hex": item["group_id_hex"],
                "welcomer_account_id_hex": item["welcomer_account_id_hex"],
                "welcomer_npub": item["welcomer_npub"],
            }
            for item in messages()
            if item.get("invite") and item["member_npub"] == state.get("npub")
            and not item.get("accepted_by") and not item.get("declined_by")
        ]}
    if cmd == "sync.accept_invite":
        lines = messages()
        found = next((
            item for item in lines
            if item.get("invite") and item["group_id_hex"] == args["group_id_hex"]
            and item["member_npub"] == state.get("npub")
            and args["expected_welcomer"] in {
                item["welcomer_account_id_hex"], item["welcomer_npub"],
            }
        ), None)
        if found is None:
            raise_error("group_invite_not_found")
        found["accepted_by"] = str(home)
        found["accepted_after_order"] = len(lines)
        with bus.open("w") as handle_:
            for item in lines:
                handle_.write(json.dumps(item) + "\n")
        state["joined_group"] = found["group_id_hex"]
        state_path().write_text(json.dumps(state))
        return {
            "group_id_hex": found["group_id_hex"],
            "welcomer_account_id_hex": found["welcomer_account_id_hex"],
            "welcomer_npub": found["welcomer_npub"],
        }
    if cmd == "sync.decline_invite":
        lines = messages()
        found = next((
            item for item in lines
            if item.get("invite") and item["group_id_hex"] == args["group_id_hex"]
            and item["member_npub"] == state.get("npub")
            and not item.get("accepted_by")
        ), None)
        if found is None:
            raise_error("group_invite_not_found")
        found["declined_by"] = str(home)
        with bus.open("w") as handle_:
            for item in lines:
                handle_.write(json.dumps(item) + "\n")
        return {"declined": True, "group_id_hex": args["group_id_hex"]}
    if cmd == "sync.send":
        if os.environ.get("FAKE_MARMOT_FAIL_SEND") == "1":
            return {"published": 0, "message_ids": []}
        with bus.open("a") as handle_:
            handle_.write(json.dumps({
                "from": str(home), "sender": state.get("account_id_hex"),
                "plaintext": args["payload"],
            }) + "\n")
        return {"published": 1, "message_ids": ["x"]}
    if cmd == "sync.poll":
        out = []
        accepted_after = state.get("joined_after_order", 0)
        if state.get("joined_group") and accepted_after == 0:
            for item in messages():
                if item.get("invite") and item.get("accepted_by") == str(home):
                    accepted_after = item.get("accepted_after_order", 0)
                    break
            state["joined_after_order"] = accepted_after
            state_path().write_text(json.dumps(state))
        for index, message in enumerate(messages(), start=1):
            if (
                "plaintext" in message
                and index > args.get("after", 0)
                and index > accepted_after
            ):
                out.append({
                    "insert_order": index, "plaintext": message["plaintext"], "kind": 9,
                    "sender": message.get("sender"),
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
