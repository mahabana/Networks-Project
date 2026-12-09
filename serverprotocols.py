"""Application-layer protocols. Both convert between wire text and one
internal dict, so the rest of the server never cares which one is used."""
import json
from urllib.parse import quote, unquote

# Protocol 1: JSON (the team's contract)
class JsonProtocol:
    name = "json"

    def decode(self, raw: str) -> dict:
        return json.loads(raw)

    def encode(self, msg: dict) -> str:
        return json.dumps(msg, separators=(",", ":"))

# Protocol 2: custom compact format, e.g.  MSG|<id>|alice|bob|hi|1760000000.0
# Fields are percent-escaped so '|' and newlines inside text are safe.
FIELDS = {
    "login": ["user"],
    "msg": ["msg_id", "from", "to", "text", "ts"],
    "ack": ["msg_id"],
    "error": ["reason"],
}

class CompactProtocol:
    name = "compact"

    def encode(self, msg: dict) -> str:
        kind = msg["type"]
        values = [quote(str(msg.get(f, "")), safe="") for f in FIELDS[kind]]
        return "|".join([kind.upper()] + values)

    def decode(self, raw: str) -> dict:
        kind, *values = raw.split("|")
        kind = kind.lower()
        msg = {"type": kind}
        for field, value in zip(FIELDS[kind], values):
            if value != "":
                msg[field] = unquote(value)
        if "ts" in msg:
            msg["ts"] = float(msg["ts"])
        return msg

PROTOCOLS = {"json": JsonProtocol(), "compact": CompactProtocol()}