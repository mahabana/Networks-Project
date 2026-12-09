// Data only: chats, seen IDs. No DOM, no networking.
let me = null;
let openUser = null;
const conversations = {};      // { bob: { messages: [], unread: 0 } }
const seenIds = new Set();     // msg_ids already displayed (used in connection.js)

// The localStorage key for this user, so each username has its own saved chats.
const storageKey = () => 'chat:' + me;

// Get the conversation with one user, creating an empty one if it doesn't exist.
function convo(user) {
  if (!conversations[user]) conversations[user] = { messages: [], unread: 0 };
  return conversations[user];
}

// Switch to a user: clear the memory, then load that user's saved chats.
export function setUser(name) {
  me = name;
  for (const k of Object.keys(conversations)) delete conversations[k];
  seenIds.clear();
  load();
}

// Simple getters used by app.js, ui.js and connection.js.
export const getUser = () => me;
export const getConversations = () => conversations;
export const getMessages = (user) => convo(user).messages;

// Make sure a conversation exists (used by "Chat with..."), and save it.
export const ensureConversation = (user) => { convo(user); save(); };

// Has this msg_id already been displayed? (de-duplication check)
export const hasSeen = (id) => seenIds.has(id);

// Remember that this msg_id was displayed, so a repeat is never shown twice.
export function markSeen(id) { seenIds.add(id); save(); }

// Remember which chat is open; opening a chat clears its unread badge.
export function setOpen(user) {
  openUser = user;
  if (user) { convo(user).unread = 0; save(); }
}

// Add a message to a conversation.
// user = the OTHER person. Outgoing and incoming both go in their conversation.
export function addMessage(user, msg) {
  const c = convo(user);
  c.messages.push(msg);
  if (!msg.mine && user !== openUser) c.unread++;   // badge only for chats that are not open
  save();
}

// Save chats and seen IDs to localStorage, so a page reload keeps them.
function save() {
  try {
    localStorage.setItem(storageKey(),
      JSON.stringify({ conversations, seen: [...seenIds] }));
  } catch (e) { /* storage unavailable: keep working in memory */ }
}

// Load this user's saved chats and seen IDs from localStorage.
function load() {
  try {
    const raw = localStorage.getItem(storageKey());
    if (!raw) return;
    const d = JSON.parse(raw);
    Object.assign(conversations, d.conversations || {});
    for (const id of d.seen || []) seenIds.add(id);
  } catch (e) { /* corrupt or unavailable: start empty */ }
}

// Mark a message as sent when its ack arrives. Returns true if it was found.
export function setMessageState(id, state) {
  for (const c of Object.values(conversations))
    for (const m of c.messages)
      if (m.msg_id === id) { m.state = state; save(); return true; }
  return false;
}

// Messages we sent but never got an ack for (used to resume after a page reload).
export function getUnsent() {
  const out = [];
  for (const [user, c] of Object.entries(conversations))
    for (const m of c.messages)
      if (m.mine && m.state === 'sending') out.push({ to: user, msg_id: m.msg_id, text: m.text });
  return out;
}
// Is there already a message with this ID in the conversation with this user?
export const hasMessage = (user, id) => convo(user).messages.some(m => m.msg_id === id);

// Add a message from the server's saved history: no unread badge, and keep the chat in time order.
export function addHistoryMessage(user, msg) {
  const c = convo(user);
  c.messages.push(msg);
  c.messages.sort((a, b) => a.ts - b.ts);
  seenIds.add(msg.msg_id);                   // so a live copy of it is never shown twice
  save();
}