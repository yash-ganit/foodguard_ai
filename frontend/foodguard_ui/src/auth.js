import { useCallback, useEffect, useRef, useState } from "react";
import { apiLogin } from "./api.js";
import {
  getStoredKey,
  setStoredKey,
  clearStoredKey,
  subscribeKey,
} from "./keyStore.js";

export {
  getStoredKey,
  setStoredKey,
  clearStoredKey,
  subscribeKey,
};

export function isLoggedIn() {
  return Boolean(getStoredKey());
}

export function logout() {
  clearStoredKey();
}

/**
 * Auth state hook. `key` is empty while logged out, `sessionExpired` becomes
 * true when a stored key was rejected (401) by the API.
 */
export function useAuth() {
  const [key, setKey] = useState(getStoredKey);
  const [sessionExpired, setSessionExpired] = useState(false);
  const hadKeyRef = useRef(Boolean(getStoredKey()));
  const voluntaryLogoutRef = useRef(false);

  useEffect(() => subscribeKey((nextKey) => {
    const hadKey = hadKeyRef.current;
    hadKeyRef.current = Boolean(nextKey);
    setKey(nextKey || "");
    // Only announce an expired session when a stored key was rejected.
    // Skip it when the clear came from the user's own sign-out action.
    if (!nextKey && hadKey) {
      if (voluntaryLogoutRef.current) {
        voluntaryLogoutRef.current = false;
      } else {
        setSessionExpired(true);
      }
    }
  }), []);

  const login = useCallback(async (apiKey) => {
    await apiLogin(apiKey);
    setStoredKey(apiKey);
    setSessionExpired(false);
  }, []);

  const logOut = useCallback(() => {
    voluntaryLogoutRef.current = true;
    clearStoredKey();
    setKey("");
  }, []);

  return { key, isLoggedIn: Boolean(key), sessionExpired, login, logout: logOut };
}
