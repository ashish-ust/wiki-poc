import { useEffect, type RefObject } from "react";
import { getTokens, authHeader } from "../auth/session";

/**
 * With cookie auth, <img src="/api/..."> just works. With bearer tokens (Cognito) the
 * browser cannot add the header, so fetch those images and swap in blob URLs.
 */
export function useAuthedImages(host: RefObject<HTMLElement | null>, key: string): void {
  useEffect(() => {
    const el = host.current;
    if (!el || !getTokens()) return;
    const urls: string[] = [];
    const state = { cancelled: false };
    const images = Array.from(el.querySelectorAll<HTMLImageElement>('img[src^="/api/"]'));
    void (async () => {
      const header = await authHeader();
      if (!header) return;
      for (const img of images) {
        const src = img.getAttribute("src");
        if (!src) continue;
        const response = await fetch(src, { headers: { Authorization: header } }).catch(() => null);
        if (state.cancelled || !response?.ok) continue;
        const url = URL.createObjectURL(await response.blob());
        urls.push(url);
        img.src = url;
      }
    })();
    return () => {
      state.cancelled = true;
      urls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [host, key]);
}
