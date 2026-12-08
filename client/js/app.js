import * as store from './store.js';
import * as ui from './ui.js';

let current = null;

const refreshList = () => ui.drawChatList(store.getConversations(), openChat);

function openChat(name) {
  current = name;
  store.setOpen(name);
  document.getElementById('chat-title').textContent = name;
  ui.drawMessages(store.getMessages(name));
  ui.show('view-chat');
}

document.getElementById('login-btn').onclick = () => {
  const name = document.getElementById('login-user').value.trim();
  if (!name) return;
  store.setUser(name);
  document.getElementById('me-name').textContent = name;
  refreshList();
  ui.show('view-list');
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
  store.addMessage(current, {
    msg_id: 'local-' + Date.now(), text, mine: true, ts: Date.now() / 1000, state: 'sending',
  });
  ui.drawMessages(store.getMessages(current));
};

document.getElementById('back-btn').onclick = () => {
  current = null;
  store.setOpen(null);
  refreshList();
  ui.show('view-list');
};