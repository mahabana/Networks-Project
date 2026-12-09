// Login, send, ack, resend timer, de-duplication, reconnect.
import * as store from './store.js';
import { createWsTransport } from './transports/ws.js';
import { createMockTransport } from './transports/mock.js';

const RESEND_AFTER_MS = 3000;   // contract rule 2
const RECONNECT_MS = 1500;

let transport = null, user = null, connected = false;
let reconnectTimer = null;
let hooks = { onUpdate() {}, onStatus() {}, onError() {} };
const pending = new Map();      // msg_id -> { to, text, lastSent }

// Make a unique message ID.
// crypto.randomUUID() only exists on https/localhost; phones use plain http, so keep a fallback.
const newId = () => (crypto.randomUUID ? crypto.randomUUID()
  : `${user}-${Date.now()}-${Math.random().toString(16).slice(2)}`);

// Called once after login: choose the transport, start the timers and connect.
export function start(name, h) {
  if (transport) return;                       // already started
  user = name;
  hooks = h;
  sessionStorage.setItem('chat-user', name);   // lets a page reload log in again by itself

  const handlers = { onOpen, onClose, onMessage };
  transport = new URLSearchParams(location.search).has('mock')
    ? createMockTransport(handlers) : createWsTransport(handlers);

  for (const u of store.getUnsent())           // resume messages that never got an ack
    pending.set(u.msg_id, { to: u.to, text: u.text, lastSent: 0 });

  setInterval(resendDue, 1000);
  window.addEventListener('online', reconnectNow);          // network came back (airplane mode off)
  document.addEventListener('visibilitychange', () => {     // phone unlocked / tab shown again
    if (!document.hidden && !connected) reconnectNow();
  });
  transport.connect();
}

// The connection opened: log in again and resend everything not yet acknowledged.
function onOpen() {
  connected = true;
  hooks.onStatus(true);
  transport.send({ type: 'login', user });                  // contract rule 5: login after every (re)connect
  for (const p of pending.values()) p.lastSent = 0;         // resend everything unacknowledged
  resendDue();
}

// The connection closed: show the banner and try again after a short delay.
function onClose() {
  connected = false;
  hooks.onStatus(false);
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(() => transport.connect(), RECONNECT_MS);   // retry until it works
}

// Reconnect right now instead of waiting for the retry timer.
function reconnectNow() {
  clearTimeout(reconnectTimer);
  transport.connect();
}

// Handle one message from the server: an ack, a chat message, or an error.
function onMessage(m) {
  if (m.type === 'ack') {
    pending.delete(m.msg_id);                               // stop resending
    if (store.setMessageState(m.msg_id, 'sent')) hooks.onUpdate();
  } else if (m.type === 'msg') {
    if (typeof m.msg_id !== 'string' || typeof m.from !== 'string' || typeof m.text !== 'string') return;
    transport.send({ type: 'ack', msg_id: m.msg_id });      // rule 3: always ack, even repeats
    if (store.hasSeen(m.msg_id)) return;                    // rule 4: never display twice
    store.markSeen(m.msg_id);
    store.addMessage(m.from, { msg_id: m.msg_id, text: m.text, mine: false, ts: m.ts });
    hooks.onUpdate();
  } else if (m.type === 'error') {
    hooks.onError(m.reason);
  }
}

// Send a new message: show it as "sending" and keep it pending until its ack arrives.
export function sendMessage(to, text) {
  const msg = { msg_id: newId(), text, mine: true, ts: Date.now() / 1000, state: 'sending' };
  store.addMessage(to, msg);                                // shows immediately as "sending"
  pending.set(msg.msg_id, { to, text, lastSent: 0 });
  resendDue();
  hooks.onUpdate();
}

// Runs every second: (re)send any message not acknowledged for 3 seconds, with the SAME msg_id.
function resendDue() {
  if (!connected) return;
  const now = Date.now();
  for (const [id, p] of pending) {
    if (now - p.lastSent >= RESEND_AFTER_MS) {
      transport.send({ type: 'msg', msg_id: id, to: p.to, text: p.text });
      p.lastSent = now;
    }
  }
}