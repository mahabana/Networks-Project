// Client-side copy of server/protocols.py: two application-layer protocols.
// Both turn a message object into text for the WebSocket, and back.
//   json    -> {"type":"msg","msg_id":"...","to":"bob","text":"..."}
//   compact -> MSG|<msg_id>|<from>|<to>|<text>|<ts>
// Load this file before your main script. Use it like this:
//   const proto = PROTOCOLS["compact"];      // or "json"
//   ws.send(proto.encode(message));
//   const message = proto.decode(event.data);

const FIELDS = {
  login: ["user"],
  msg: ["msg_id", "from", "to", "text", "ts"],
  ack: ["msg_id"],
  error: ["reason"],
};

// Percent-escape a field so "|" and newlines inside text are safe.
// Same output as Python's quote(value, safe=""): also escapes ! ' ( ) *
function escapeField(value) {
  return encodeURIComponent(String(value)).replace(
    /[!'()*]/g,
    c => "%" + c.charCodeAt(0).toString(16).toUpperCase()
  );
}

const JsonProtocol = {
  name: "json",
  encode(msg) { return JSON.stringify(msg); },
  decode(raw) { return JSON.parse(raw); },
};

const CompactProtocol = {
  name: "compact",

  encode(msg) {
    const fields = Object.prototype.hasOwnProperty.call(FIELDS, msg.type) ? FIELDS[msg.type] : null;
    if (!fields) throw new Error("unknown message type: " + msg.type);
    const values = fields.map(f =>
      escapeField(msg[f] === undefined || msg[f] === null ? "" : msg[f]));
    return [msg.type.toUpperCase(), ...values].join("|");
  },

  decode(raw) {
    const parts = raw.split("|");
    const type = parts[0].toLowerCase();
    const fields = Object.prototype.hasOwnProperty.call(FIELDS, type) ? FIELDS[type] : null;
    if (!fields) throw new Error("unknown message type: " + parts[0]);
    const msg = { type };
    fields.forEach((field, i) => {
      const value = parts[i + 1];
      if (value !== undefined && value !== "") msg[field] = decodeURIComponent(value);
    });
    if (msg.ts !== undefined) msg.ts = parseFloat(msg.ts);
    return msg;
  },
};

const PROTOCOLS = { json: JsonProtocol, compact: CompactProtocol };