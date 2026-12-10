// Real WebSocket transport. Same interface as mock.js: connect, send, close.
// The message format (json or compact) comes from protocols.js, loaded before the app.
export function createWsTransport(handlers, protoName = 'json') {
  const proto = PROTOCOLS[protoName] || PROTOCOLS.json;
  let ws = null;
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const url = `${scheme}://${location.host}/ws?proto=${proto.name}`;

  return {
    // Open a new socket (dropping any old one first).
    connect() {
      if (ws) {                       // drop the old socket completely, so its late events are ignored
        ws.onopen = ws.onclose = ws.onmessage = ws.onerror = null;
        try { ws.close(); } catch (e) {}
      }
      const sock = new WebSocket(url);
      ws = sock;
      sock.onopen = () => handlers.onOpen();
      sock.onclose = () => handlers.onClose();
      sock.onerror = () => {};        // onclose always follows an error
      sock.onmessage = (e) => {
        let obj;
        try { obj = proto.decode(e.data); } catch (err) { return; }   // ignore malformed messages
        handlers.onMessage(obj);
      };
    },
    // Send one message object, encoded with the chosen protocol. Returns false if it could not be sent.
    send(obj) {
      if (!ws || ws.readyState !== WebSocket.OPEN) return false;
      try { ws.send(proto.encode(obj)); return true; }
      catch (err) { return false; }  // encode fails for message types the protocol does not have
    },
    // Close for good: detach the handlers first, so this socket's late events are ignored.
    close() {
      if (ws) {
        ws.onopen = ws.onclose = ws.onmessage = ws.onerror = null;
        ws.close();
        ws = null;
      }
    },
  };
}