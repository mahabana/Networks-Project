// Data only: chats, seen IDs, pending messages
// Data only: chats, seen IDs. No DOM, no networking.
let me = null;
let openUser = null;
const conversations = {};      // { bob: { messages: [], unread: 0 } }
const seenIds = new Set();     // msg_ids already displayed (used in connection.js later)

const storageKey = () => 'chat:' + me;

function convo(user) {
  if (!conversations[user]) conversations[user] = { messages: [], unread: 0 };
  return conversations[user];
}

export function setUser(name) {
  me = name;
  for (const k of Object.keys(conversations)) delete conversations[k];
  seenIds.clear();
  load();
}
export const getUser = () => me;
export const getConversations = () => conversations;
export const getMessages = (user) => convo(user).messages;
export const ensureConversation = (user) => { convo(user); save(); };
export const hasSeen = (id) => seenIds.has(id);
export function markSeen(id) { seenIds.add(id); save(); }

export function setOpen(user) {
  openUser = user;
  if (user) { convo(user).unread = 0; save(); }
}

// user = the OTHER person. Outgoing and incoming both go in their conversation.
export function addMessage(user, msg) {
  const c = convo(user);
  c.messages.push(msg);
  if (!msg.mine && user !== openUser) c.unread++;
  save();
}

function save() {
  try {
    localStorage.setItem(storageKey(),
      JSON.stringify({ conversations, seen: [...seenIds] }));
  } catch (e) { /* storage unavailable: keep working in memory */ }
}

function load() {
  try {
    const raw = localStorage.getItem(storageKey());
    if (!raw) return;
    const d = JSON.parse(raw);
    Object.assign(conversations, d.conversations || {});
    for (const id of d.seen || []) seenIds.add(id);
  } catch (e) { /* corrupt or unavailable: start empty */ }
}