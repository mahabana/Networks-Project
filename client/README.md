# Client

Plain HTML, CSS and JavaScript (ES modules). The server sends `index.html` at `/` and everything else under `/static/`.

## Run
1. From the project root: `python server/server.py`
2. Open `http://localhost:8080`, or `http://<laptop-ip>:8080` on a phone (type `http://` yourself).

## Login screen
- Username, optional password (empty = guest), optional shared passphrase (empty = no encryption), and protocol (`json` or `compact`; compact is guest-only).

## Files
- `index.html`, `css/style.css`: the screens
- `js/app.js`, `js/store.js`, `js/ui.js`, `js/connection.js`: the client logic
- `js/transports/ws.js`, `js/transports/mock.js`: real WebSocket and fake server
- `clientcrypto.js`, `nacl-fast.min.js`, `protocols.js`: encryption and the two message formats (Member 2)
- `debug.html`: example client from Member 1

## Test tools
- `?mock=1`: fake server (leave the password and passphrase empty). In the console: `mockControls.dropAcks = true`, `mockControls.duplicateReplies = true`, `mockControls.disconnect()`
- `?debug=1`: adds a "Send 1-20" button