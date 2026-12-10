// Drawing only: no networking, no storage.

// Show one screen (login, list or chat) and hide the others.
export function show(id) {
  for (const v of document.querySelectorAll('.view')) v.hidden = (v.id !== id);
}

// Draw the list of conversations, with an unread badge where needed.
// onOpen(name) is called when a row is clicked.
export function drawChatList(chats, onOpen) {
  const list = document.getElementById('chat-list');
  list.textContent = '';                          // clear the old rows first
  for (const [name, c] of Object.entries(chats)) {
    const li = document.createElement('li');
    const label = document.createElement('span');
    label.textContent = name;
    li.appendChild(label);
    if (c.unread > 0) {
      const badge = document.createElement('span');
      badge.className = 'badge';
      badge.textContent = c.unread;
      li.appendChild(badge);
    }
    li.onclick = () => onOpen(name);
    list.appendChild(li);
  }
}

// Draw all messages of the open chat as bubbles, and scroll to the newest one.
export function drawMessages(msgs) {
  const box = document.getElementById('messages');
  box.textContent = '';                           // clear the old bubbles first
  for (const m of msgs) {
    const b = document.createElement('div');
    b.className = m.mine ? 'bubble mine' : 'bubble';
    b.dir = 'auto';                               // Arabic aligns to the right by itself
    const body = document.createElement('span');
    body.textContent = m.text;                    // never innerHTML
    b.appendChild(body);
    if (m.mine) {                                 // "…" = sending, "✓" = server got it
      const s = document.createElement('span');
      s.className = 'state';
      s.textContent = m.state === 'sent' ? ' ✓' : ' …';
      b.appendChild(s);
    }
    box.appendChild(b);
  }
  box.scrollTop = box.scrollHeight;               // stay at the newest message
}