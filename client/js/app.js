import * as store from './store.js';
import * as ui from './ui.js';
import * as conn from './connection.js';

let current = null;
let connected = false;
const banner = document.getElementById('banner');
let errTimer = null;

const refreshList = () => ui.drawChatList(store.getConversations(), openChat);
function refreshAll() {
  refreshList();
  if (current) ui.drawMessages(store.getMessages(current));
}

function showStatus(isConnected) {
  connected = isConnected;
  banner.textContent = 'Connecting...';
  banner.hidden = isConnected;
}
function showError(reason) {                    // show a server error for 3 seconds
  banner.textContent = reason;
  banner.hidden = false;
  clearTimeout(errTimer);
  errTimer = setTimeout(() => { banner.textContent = 'Connecting...'; banner.hidden = connected; }, 3000);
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