// Wires the screens (ui.js), the data (store.js) and the network (connection.js) together.
import * as store from './store.js';
import * as ui from './ui.js';
import * as conn from './connection.js';

let current = null;                              // the user whose chat is open, or null
let connected = false;
let everConnected = false;                       // remembers if we were ever connected
const banner = document.getElementById('banner');
const loginError = document.getElementById('login-error');
const loginBtn = document.getElementById('login-btn');
const passInput = document.getElementById('login-pass');
const protoSelect = document.getElementById('login-proto');
let errTimer = null;

// Readable texts for the server's login errors.
const AUTH_TEXT = {
  bad_password: 'Wrong password.',
  password_required: 'This name is registered. Enter its password.',
  invalid_username: 'Username: 3 to 32 letters, digits, _ or -.',
  invalid_registration: 'The password needs at least 4 characters.',
};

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

// Show a message in the banner for 3 seconds, then go back to the normal status.
function showError(reason) {
  banner.textContent = reason;
  banner.hidden = false;
  clearTimeout(errTimer);
  errTimer = setTimeout(() => { banner.textContent = statusText(); banner.hidden = connected; }, 3000);
}

// Open the chat with one user, show its messages, and ask the server for the saved history.
function openChat(name) {
  current = name;
  store.setOpen(name);
  document.getElementById('chat-title').textContent = name;
  ui.drawMessages(store.getMessages(name));
  ui.show('view-chat');
  conn.requestHistory(name);
}

// The server accepted the password login: leave the login screen (only the first time).
function onLoginOk(status) {
  if (!document.getElementById('view-login').hidden) ui.show('view-list');
  if (status === 'registered') showError('Account created');
}

// The server refused the login: stop reconnecting and show the reason on the login screen.
function onAuthError(reason) {
  conn.stop();
  banner.hidden = true;
  loginBtn.disabled = false;
  loginError.textContent = AUTH_TEXT[reason] || reason;
  loginError.hidden = false;
  ui.show('view-login');
}

// Log in as a user: load their chats, make the encryption key (if a passphrase was typed), and connect.
// With a password we wait for the server's answer; without one we are a guest and go straight in.
async function enter(name, password, passphrase, proto) {
  loginBtn.disabled = true;                      // no double clicks while we work
  store.setUser(name);
  document.getElementById('me-name').textContent = name;
  refreshList();
  showStatus(false);
  const key = passphrase ? await deriveKey(passphrase) : null;   // deriveKey comes from clientcrypto.js; runs once
  conn.start({ name, password, key, proto }, {
    onUpdate: refreshAll, onStatus: showStatus, onError: showError, onLoginOk, onAuthError,
  });
  if (!password) ui.show('view-list');
}

// The compact protocol has no password, login_ok or history messages, so it is guest-only.
protoSelect.onchange = () => {
  const compact = protoSelect.value === 'compact';
  passInput.disabled = compact;
  if (compact) passInput.value = '';
};

// Join button.
loginBtn.onclick = () => {
  const name = document.getElementById('login-user').value.trim();
  const proto = protoSelect.value;
  const password = proto === 'compact' ? '' : passInput.value;   // not trimmed
  const passphrase = document.getElementById('login-key').value;
  loginError.hidden = true;
  if (name) enter(name, password, passphrase, proto);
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

// After a reload only plain guests (no password, no passphrase) log in again by themselves.
const saved = sessionStorage.getItem('chat-user');
if (saved) enter(saved, '', '', sessionStorage.getItem('chat-proto') || 'json');

// Test helper. Open the page with ?debug=1 to get a button that sends 1..20 quickly.
if (new URLSearchParams(location.search).has('debug')) {
  const btn = document.createElement('button');
  btn.textContent = 'Send 1-20';
  btn.onclick = () => { if (current) for (let i = 1; i <= 20; i++) conn.sendMessage(current, String(i)); };
  document.querySelector('#view-chat .input-bar').appendChild(btn);
}