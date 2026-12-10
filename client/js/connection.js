// Login, send, ack, resend timer, de-duplication, reconnect, history, end-to-end encryption.
import * as store from './store.js';
import { createWsTransport } from './transports/ws.js';
import { createMockTransport } from './transports/mock.js';

const RESEND_AFTER_MS = 3000;   // contract rule 2
const RECONNECT_MS = 1500;
// Error reasons that mean "login refused" (the server keeps the socket open but not logged in).
const AUTH_ERRORS = ['bad_password', 'password_required', 'invalid_username', 'invalid_registration'];
const UNREADABLE = '[could not decrypt]';

let transport = null, user = null, password = '', key = null, protoName = 'json', connected = false;
let timersStarted = false;
let reconnectTimer = null;
let hooks = { onUpdate() {}, onStatus() {}, onError() {}, onLoginOk() {}, onAuthError() {} };
const pending = new Map();      // msg_id -> { to, text, lastSent }; text is what goes on the wire

// Make a unique message ID.
// crypto.randomUUID() only exists on https/localhost; phones use plain http, so keep a fallback.
const newId = () => (crypto.randomUUID ? crypto.randomUUID()
  : `${user}-${Date.now()}-${Math.random().toString(16).slice(2)}`);

// Text to put on the wire: encrypted when we have a key (encryptText is from clientcrypto.js).
async function wireText(plain) {
  return key ? await encryptText(key, plain) : plain;
}

// Text to show for a received text: decrypted when we have a key. A wrong key gives a placeholder.
async function readText(wire) {
  if (!key) return wire;
  const plain = await decryptText(key, wire);
  return plain === null ? UNREADABLE : plain;
}

// Called after the login form. opts = { name, password, key, proto }; key is the encryption key or null.
export async function start(opts, h) {
  if (transport) return;                       // already started
  user = opts.name;
  password = opts.password || '';              // kept in memory only, never saved
  key = opts.key || null;                      // kept in memory only, never saved or sent
  protoName = opts.proto || 'json';
  hooks = { ...hooks, ...h };                  // keep default hooks for any the caller leaves out
  if (password || key) {                       // secrets are not saved, so a reload asks for them again
    sessionStorage.removeItem('chat-user');
    sessionStorage.removeItem('chat-proto');
  } else {                                     // a plain guest logs in again by itself after a reload
    sessionStorage.setItem('chat-user', user);
    sessionStorage.setItem('chat-proto', protoName);
  }

  const handlers = { onOpen, onClose, onMessage };
  transport = new URLSearchParams(location.search).has('mock')
    ? createMockTransport(handlers) : createWsTransport(handlers, protoName);

  for (const u of store.getUnsent())           // resume messages that never got an ack (encrypted again)
    pending.set(u.msg_id, { to: u.to, text: await wireText(u.text), lastSent: 0 });
  if (!transport) return;                      // stop() was called while we were encrypting

  if (!timersStarted) {                        // set these up only once, even if start() is called again
    timersStarted = true;
    setInterval(resendDue, 1000);
    window.addEventListener('online', reconnectNow);          // network came back (airplane mode off)
    document.addEventListener('visibilitychange', () => {     // phone unlocked / tab shown again
      if (!document.hidden && !connected) reconnectNow();
    });
  }
  transport.connect();
}

// Stop for good (used after a refused login). start() can be called again afterwards.
export function stop() {
  clearTimeout(reconnectTimer);
  if (transport) transport.close();
  transport = null;
  connected = false;
  password = '';
  key = null;
  pending.clear();
}

// The connection opened: log in again (with the password, if any) and resend everything not yet acknowledged.
function onOpen() {
  connected = true;
  hooks.onStatus(true);
  transport.send(password ? { type: 'login', user, password } : { type: 'login', user });   // contract rule 5
  for (const p of pending.values()) p.lastSent = 0;         // resend everything unacknowledged
  resendDue();
}

// The connection closed: show the banner and try again after a short delay.
function onClose() {
  connected = false;
  hooks.onStatus(false);
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(() => { if (transport) transport.connect(); }, RECONNECT_MS);
}

// Reconnect right now instead of waiting for the retry timer.
function reconnectNow() {
  if (!transport) return;
  clearTimeout(reconnectTimer);
  transport.connect();
}

// Handle one message from the server: ack, chat message, login answer, history, or error.
async function onMessage(m) {
  if (m.type === 'ack') {
    pending.delete(m.msg_id);                               // stop resending
    if (store.setMessageState(m.msg_id, 'sent')) hooks.onUpdate();
  } else if (m.type === 'msg') {
    if (typeof m.msg_id !== 'string' || typeof m.from !== 'string' || typeof m.text !== 'string') return;
    transport.send({ type: 'ack', msg_id: m.msg_id });      // rule 3: always ack, even repeats and unreadable ones
    if (store.hasSeen(m.msg_id)) return;                    // rule 4: never display twice
    store.markSeen(m.msg_id);                               // mark first, so a repeat that arrives while we decrypt is skipped
    const shown = await readText(m.text);
    store.addMessage(m.from, { msg_id: m.msg_id, text: shown, mine: false, ts: m.ts });
    hooks.onUpdate();
  } else if (m.type === 'login_ok') {
    hooks.onLoginOk(m.status);                              // "registered" or "ok"
  } else if (m.type === 'history') {
    await addHistory(m);
  } else if (m.type === 'error') {
    if (AUTH_ERRORS.includes(m.reason)) hooks.onAuthError(m.reason);   // login refused: do not retry
    else hooks.onError(m.reason);
  }
}

// Merge a history answer into the chat: skip messages already shown, keep the rest in time order.
async function addHistory(m) {
  if (typeof m.with !== 'string' || !Array.isArray(m.messages)) return;
  let added = false;
  for (const h of m.messages) {
    if (!h || typeof h.msg_id !== 'string' || typeof h.text !== 'string') continue;
    if (store.hasMessage(m.with, h.msg_id) || store.hasSeen(h.msg_id)) continue;   // already shown (client rule 4)
    const text = await readText(h.text);
    if (store.hasMessage(m.with, h.msg_id)) continue;       // it arrived live while we were decrypting
    const mine = h.from === user;
    const msg = { msg_id: h.msg_id, text, mine, ts: h.ts };
    if (mine) msg.state = 'sent';                           // the server has it, so show a tick, not "..."
    store.addHistoryMessage(m.with, msg);
    added = true;
  }
  if (added) hooks.onUpdate();
}

// Ask the server for the saved conversation with one user (the answer arrives as a "history" message).
// The compact protocol has no history message, so nothing is asked there.
export function requestHistory(withUser) {
  if (connected && protoName !== 'compact') transport.send({ type: 'history', with: withUser, limit: 50 });
}

// Send a new message: show it as plain text, and keep it pending until its ack arrives.
// The same ciphertext is reused for every resend.
export async function sendMessage(to, text) {
  const wire = await wireText(text);
  const msg = { msg_id: newId(), text, mine: true, ts: Date.now() / 1000, state: 'sending' };
  store.addMessage(to, msg);                                // our own message is shown as plain text
  pending.set(msg.msg_id, { to, text: wire, lastSent: 0 });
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