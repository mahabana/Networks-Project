import * as store from './store.js';
import * as ui from './ui.js';
import * as conn from './connection.js';

let current = null;
let connected = false;
let everConnected = false;                       // NEW: remembers if we were ever connected
const banner = document.getElementById('banner');
let errTimer = null;

// NEW: "Connecting..." on first load, "Connection lost..." after we were connected once
const statusText = () => everConnected ? 'Connection lost. Reconnecting...' : 'Connecting...';

const refreshList = () => ui.drawChatList(store.getConversations(), openChat);
function refreshAll() {
  refreshList();
  if (current) ui.drawMessages(store.getMessages(current));
}

function showStatus(isConnected) {               // CHANGED
  connected = isConnected;
  if (isConnected) everConnected = true;
  banner.textContent = statusText();
  banner.hidden = isConnected;
}
function showError(reason) {                     // CHANGED (only the line inside setTimeout)
  banner.textContent = reason;
  banner.hidden = false;
  clearTimeout(errTimer);
  errTimer = setTimeout(() => { banner.textContent = statusText(); banner.hidden = connected; }, 3000);
}

function openChat(name) {
  current = name;
  store.setOpen(name);
  document.getElementById('chat-title').textContent = name;
  ui.drawMessages(store.getMessages(name));
  ui.show('view-chat');
}

function enter(name) {
  store.setUser(name);
  document.getElementById('me-name').textContent = name;
  refreshList();
  ui.show('view-list');
  showStatus(false);
  conn.start(name, { onUpdate: refreshAll, onStatus: showStatus, onError: showError });
}

document.getElementById('login-btn').onclick = () => {
  const name = document.getElementById('login-user').value.trim();
  if (name) enter(name);
};

document.getElementById('new-chat-btn').onclick = () => {
  const input = document.getElementById('new-chat-user');
  const name = input.value.trim();
  if (!name) return;
  input.value = '';
  store.ensureConversation(name);
  openChat(name);
};

document.getElementById('send-btn').onclick = () => {
  const input = document.getElementById('msg-input');
  const text = input.value;
  if (!text.trim() || !current) return;
  input.value = '';
  conn.sendMessage(current, text);              // sends the original text, untrimmed
};

document.getElementById('back-btn').onclick = () => {
  current = null;
  store.setOpen(null);
  refreshList();
  ui.show('view-list');
};

const saved = sessionStorage.getItem('chat-user');   // after a page reload, log in again by itself
if (saved) enter(saved);

// NEW: test helper. Open the page with ?debug=1 to get a button that sends 1..20 quickly.
if (new URLSearchParams(location.search).has('debug')) {
  const btn = document.createElement('button');
  btn.textContent = 'Send 1-20';
  btn.onclick = () => { if (current) for (let i = 1; i <= 20; i++) conn.sendMessage(current, String(i)); };
  document.querySelector('#view-chat .input-bar').appendChild(btn);
}