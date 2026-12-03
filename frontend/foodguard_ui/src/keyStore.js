const KEY_STORAGE_NAME = "foodguard_api_key";
const listeners = new Set();

function safeStorage() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

export function getStoredKey() {
  const storage = safeStorage();
  return storage ? storage.getItem(KEY_STORAGE_NAME) || "" : "";
}

export function setStoredKey(key) {
  const storage = safeStorage();
  if (storage) storage.setItem(KEY_STORAGE_NAME, key);
  listeners.forEach((listener) => listener(key));
}

export function clearStoredKey() {
  const storage = safeStorage();
  if (storage) storage.removeItem(KEY_STORAGE_NAME);
  listeners.forEach((listener) => listener(""));
}

export function subscribeKey(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
