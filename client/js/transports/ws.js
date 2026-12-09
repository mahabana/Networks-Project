// Real WebSocket transport
// Real WebSocket transport. Same interface as mock.js: connect, send, close.
export function createWsTransport(handlers) {
  let ws = null;
  const url = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`;

  return {
    connect() {
      if (ws) {                       // drop the old socket completely, so stale events are ignored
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
        try { obj = JSON.parse(e.data); } catch (err) { return; }   // ignore malformed JSON
        handlers.onMessage(obj);
      };
    },
    send(obj) {
      if (ws && ws.readyState === WebSocket.OPEN) { ws.send(JSON.stringify(obj)); return true; }
      return false;
    },
    close() {
      if (ws) {                       // detach the handlers first, so this socket's late events are ignored
        ws.onopen = ws.onclose = ws.onmessage = ws.onerror = null;
        ws.close();
        ws = null;
      }
    },  };
}