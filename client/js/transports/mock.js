// Fake transport for testing without the server
// Fake transport: behaves like the finished server, for testing without it.
// Use it by opening the page with ?mock=1. Controls are on window.mockControls.
export function createMockTransport(handlers) {
  let open = false, me = null;
  const controls = window.mockControls = {
    dropAcks: false,          // true: never send acks (tests the 3-second resend)
    duplicateReplies: false,  // true: deliver every reply twice (tests de-duplication)
    disconnect() { if (open) { open = false; handlers.onClose(); } },   // tests reconnect
  };
  return {
    connect() { setTimeout(() => { open = true; handlers.onOpen(); }, 100); },
    close() { open = false; },
    send(obj) {
      if (!open) return false;
      if (obj.type === 'login') me = obj.user;
      if (obj.type === 'msg') {
        if (!controls.dropAcks)
          setTimeout(() => open && handlers.onMessage({ type: 'ack', msg_id: obj.msg_id }), 200);
        setTimeout(() => {
          if (!open) return;
          // reply id is derived from the message id, so a resent message gives the same reply id
          const reply = { type: 'msg', msg_id: 'mock-' + obj.msg_id, from: obj.to,
                          to: me, text: 'echo: ' + obj.text, ts: Date.now() / 1000 };
          handlers.onMessage(reply);
          if (controls.duplicateReplies) handlers.onMessage(reply);
        }, 400);
      }
      return true;
    },
  };
}