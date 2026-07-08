import { useEffect } from "react";

type Handler = (event: KeyboardEvent) => void;

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/**
 * Global shortcuts. `mod+k` style combos fire anywhere; bare keys and `g x` sequences are
 * ignored while the user is typing in a field.
 */
export function useHotkeys(bindings: Record<string, Handler>): void {
  useEffect(() => {
    let pending: string | null = null;
    let timer: number | undefined;

    function onKeyDown(event: KeyboardEvent) {
      const key = event.key.toLowerCase();
      const mod = event.ctrlKey || event.metaKey;

      if (mod) {
        bindings[`mod+${key}`]?.(event);
        return;
      }
      if (isTyping(event.target) || event.altKey) return;

      if (pending) {
        const combo = `${pending} ${key}`;
        pending = null;
        window.clearTimeout(timer);
        if (bindings[combo]) {
          event.preventDefault();
          bindings[combo](event);
          return;
        }
      }
      if (key === "g") {
        pending = "g";
        timer = window.setTimeout(() => (pending = null), 900);
        return;
      }
      bindings[key]?.(event);
    }

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.clearTimeout(timer);
    };
  }, [bindings]);
}
