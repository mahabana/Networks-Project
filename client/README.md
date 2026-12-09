# Client

Plain HTML, CSS and JavaScript (ES modules). The server sends `index.html` at `/` and everything else under `/static/`.

## Run
1. From the project root: `python server/server.py`
2. Open `http://localhost:8080`, or `http://<laptop-ip>:8080` on a phone (type `http://` yourself).

## Files
- `index.html`, `css/style.css`: the three screens (login, chat list, chat view)
- `js/app.js`: connects the screens to the other modules
- `js/store.js`: data only (chats, seen IDs), saved in `localStorage`
- `js/ui.js`: drawing only, no networking
- `js/connection.js`: login, ACK, 3 s resend, de-duplication, reconnect
- `js/transports/ws.js`: real WebSocket
- `js/transports/mock.js`: fake server for tests

## Test tools
- `?mock=1`: use the fake server. In the console: `mockControls.dropAcks = true`, `mockControls.duplicateReplies = true`, `mockControls.disconnect()`
- `?debug=1`: adds a "Send 1-20" button