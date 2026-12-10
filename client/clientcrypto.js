// End-to-end encryption for chat messages.
// Uses tweetnacl "secretbox": XSalsa20 (encryption) + Poly1305 (tamper check).
// Needs nacl-fast.min.js loaded first. Works on plain http (no crypto.subtle).

// Turn the shared passphrase into a 32-byte key.
// We hash many times (key stretching) so guessing the passphrase is slower.
function deriveKeySync(passphrase) {
  let data = new TextEncoder().encode("networks-project-salt:" + passphrase);
  for (let i = 0; i < 10000; i++) {
    data = nacl.hash(data);              // SHA-512, 64 bytes each round
  }
  return data.slice(0, 32);
}

async function deriveKey(passphrase) {
  return deriveKeySync(passphrase);
}

// Encrypt text. Returns a base64 string to put in the "text" field.
// Layout: [24-byte random nonce][encrypted bytes + 16-byte tag]
async function encryptText(key, plaintext) {
  const nonce = nacl.randomBytes(24);    // new random nonce for every message
  const box = nacl.secretbox(new TextEncoder().encode(plaintext), nonce, key);
  const out = new Uint8Array(nonce.length + box.length);
  out.set(nonce);
  out.set(box, nonce.length);
  return btoa(String.fromCharCode(...out));
}

// Decrypt. Returns the original text, or null if the key is wrong
// or the message was changed on the way.
async function decryptText(key, b64) {
  try {
    const buf = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
    const plain = nacl.secretbox.open(buf.slice(24), buf.slice(0, 24), key);
    return plain ? new TextDecoder().decode(plain) : null;
  } catch (e) {
    return null;
  }
}
