// Wires the screens (ui.js), the data (store.js) and the network (connection.js) together.
import * as store from './store.js';
import * as ui from './ui.js';
import * as conn from './connection.js';

let current = null;                              // the user whose chat is open, or null
let connected = false;
let everConnected = false;                       // remembers if we were ever connected
const banner = document.getElementById('banner');
let errTimer = null;

// Banner text: "Connecting..." on first load, "Connection lost..." after we were connected once.
const statusText = () => everConnected ? 'Connection lost. Reconnecting...' : 'Connecting...';

// Redraw the chat list.
const refreshList = () => ui.drawChatList(store.getConversations(), openChat);

// Redraw the chat list and, if a chat is open, its messages.
function refreshAll() {
  refreshList();
  if (current) ui.drawMessages(store.getMessages(current));
}

// Show or hide the connection banner.
function showStatus(isConnected) {
  connected = isConnected;
  if (isConnected) everConnected = true;
  banner.textContent = statusText();
  banner.hidden = isConnected;
}

// Show a server error in the banner for 3 seconds, then go back to the normal status.
function showError(reason) {
  banner.textContent = reason;
  banner.hidden = false;
  clearTimeout(errTimer);
  errTimer = setTimeout(() => { banner.textContent = statusText(); banner.hidden = connected; }, 3000);
}

// Open the chat with one user and show its messages.
function openChat(name) {
  current = name;
  store.setOpen(name);
  document.getElementById('chat-title').textContent = name;
  ui.drawMessages(store.getMessages(name));
  ui.show('view-chat');
}

// Log in as a user: load their chats, show the list, and start the connection.
function enter(name) {
  store.setUser(name);
  document.getElementById('me-name').textContent = name;
  refreshList();
  ui.show('view-list');
  showStatus(false);
  conn.start(name, { onUpdate: refreshAll, onStatus: showStatus, onError: showError });
}

// Join button.
document.getElementById('login-btn').onclick = () => {
  const name = document.getElementById('login-user').value.trim();
  if (name) enter(name);
};

// "Chat with..." button: start a conversation with a user.
document.getElementById('new-chat-btn').onclick = () => {
  const input = document.getElementById('new-chat-user');
  const name = input.value.trim();
  if (!name) return;
  input.value = '';
  store.ensureConversation(name);
  openChat(name);
};

// Send button: send the text to the open chat.
document.getElementById('send-btn').onclick = () => {
  const input = document.getElementById('msg-input');
  const text = input.value;
  if (!text.trim() || !current) return;
  input.value = '';
  conn.sendMessage(current, text);              // sends the original text, untrimmed
};

// Back button: close the chat and return to the list.
document.getElementById('back-btn').onclick = () => {
  current = null;
  store.setOpen(null);
  refreshList();
  ui.show('view-list');
};

const saved = sessionStorage.getItem('chat-user');   // after a page reload, log in again by itself
if (saved) enter(saved);

// Test helper. Open the page with ?debug=1 to get a button that sends 1..20 quickly.
if (new URLSearchParams(location.search).has('debug')) {
  const btn = document.createElement('button');
  btn.textContent = 'Send 1-20';
  btn.onclick = () => { if (current) for (let i = 1; i <= 20; i++) conn.sendMessage(current, String(i)); };
  document.querySelector('#view-chat .input-bar').appendChild(btn);
}