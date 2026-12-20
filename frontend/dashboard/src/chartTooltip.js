import { useEffect } from "react";

const TIP_SELECTOR = "[data-tt-title], [data-tt-value]";
const TIP_PARTS = [
  ["kicker", "tt-kicker"],
  ["title", "tt-title"],
  ["value", "tt-value"],
  ["sub", "tt-sub"],
];

function clean(value) {
  if (value === null || value === undefined || value === "") return undefined;
  return String(value);
}

/** Atribut data-tt-* untuk tooltip dashboard. */
export function tipData({ kicker, title, value, sub } = {}) {
  return {
    "data-tt-kicker": clean(kicker),
    "data-tt-title": clean(title),
    "data-tt-value": clean(value),
    "data-tt-sub": clean(sub),
  };
}

/**
 * Satu tooltip mengambang untuk semua visualisasi dashboard.
 * Konten diambil dari atribut data-tt-* pada elemen yang di-hover/di-fokus.
 */
export function useChartTooltip(rootRef, tooltipRef) {
  useEffect(() => {
    const root = rootRef.current;
    const tooltip = tooltipRef.current;
    if (!root || !tooltip) return undefined;

    const parts = Object.fromEntries(
      TIP_PARTS.map(([key, className]) => [key, tooltip.querySelector(`.${className}`)]),
    );
    let visible = false;

    const hide = () => {
      if (!visible) return;
      visible = false;
      tooltip.classList.remove("is-visible");
      tooltip.setAttribute("aria-hidden", "true");
    };

    const place = (x, y, anchor) => {
      const pad = 12;
      const rect = tooltip.getBoundingClientRect();
      let left;
      let top;

      if (anchor) {
        left = anchor.left + anchor.width / 2 - rect.width / 2;
        top = anchor.top - rect.height - 10;
        if (top < pad) top = anchor.bottom + 10;
      } else {
        left = x + 14;
        top = y - rect.height - 14;
        if (left + rect.width + pad > window.innerWidth) left = x - rect.width - 14;
        if (top < pad) top = y + 18;
      }

      const maxLeft = Math.max(pad, window.innerWidth - rect.width - pad);
      const maxTop = Math.max(pad, window.innerHeight - rect.height - pad);
      left = Math.min(Math.max(pad, left), maxLeft);
      top = Math.min(Math.max(pad, top), maxTop);

      tooltip.style.left = `${left}px`;
      tooltip.style.top = `${top}px`;
    };

    const show = (target, x, y, anchor) => {
      let found = false;
      TIP_PARTS.forEach(([key]) => {
        const text = target.getAttribute(`data-tt-${key}`) || "";
        const node = parts[key];
        if (!node) return;
        node.textContent = text;
        node.hidden = !text;
        if (text) found = true;
      });
      if (!found) return;

      visible = true;
      tooltip.classList.add("is-visible");
      tooltip.setAttribute("aria-hidden", "false");
      place(x, y, anchor);
    };

    const findTarget = (event) => {
      if (!(event.target instanceof Element)) return null;
      const target = event.target.closest(TIP_SELECTOR);
      if (!target || !root.contains(target)) return null;
      return target;
    };

    const onOver = (event) => {
      if (event.pointerType === "touch") return;
      const target = findTarget(event);
      if (!target) return;
      if (event.relatedTarget instanceof Node && target.contains(event.relatedTarget)) return;
      show(target, event.clientX, event.clientY);
    };

    const onMove = (event) => {
      if (!visible || event.pointerType === "touch") return;
      const target = findTarget(event);
      if (!target) {
        hide();
        return;
      }
      place(event.clientX, event.clientY);
    };

    const onOut = (event) => {
      if (event.pointerType === "touch") return;
      const target = findTarget(event);
      if (!target) return;
      if (event.relatedTarget instanceof Node && target.contains(event.relatedTarget)) return;
      hide();
    };

    const onPointerDown = (event) => {
      if (event.pointerType !== "touch") return;
      const target = findTarget(event);
      if (!target) {
        hide();
        return;
      }
      show(target, event.clientX, event.clientY);
    };

    // Tap di luar elemen bermanfaat menutup tooltip sentuh sebelumnya.
    const onDocumentDown = (event) => {
      if (event.pointerType === "touch") hide();
    };

    const onFocus = (event) => {
      const target = findTarget(event);
      if (!target) return;
      const rect = target.getBoundingClientRect();
      show(target, rect.left + rect.width / 2, rect.top, rect);
    };

    const onBlur = (event) => {
      if (findTarget(event)) hide();
    };

    const onKeyDown = (event) => {
      if (event.key === "Escape") hide();
    };

    const onViewportChange = () => hide();

    root.addEventListener("pointerover", onOver);
    root.addEventListener("pointermove", onMove);
    root.addEventListener("pointerout", onOut);
    root.addEventListener("pointerdown", onPointerDown);
    root.addEventListener("focusin", onFocus);
    root.addEventListener("focusout", onBlur);
    document.addEventListener("pointerdown", onDocumentDown, true);
    document.addEventListener("keydown", onKeyDown);
    window.addEventListener("wheel", onViewportChange, { passive: true });
    window.addEventListener("touchmove", onViewportChange, { passive: true });
    window.addEventListener("scroll", onViewportChange, true);
    window.addEventListener("resize", onViewportChange);

    return () => {
      root.removeEventListener("pointerover", onOver);
      root.removeEventListener("pointermove", onMove);
      root.removeEventListener("pointerout", onOut);
      root.removeEventListener("pointerdown", onPointerDown);
      root.removeEventListener("focusin", onFocus);
      root.removeEventListener("focusout", onBlur);
      document.removeEventListener("pointerdown", onDocumentDown, true);
      document.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("wheel", onViewportChange);
      window.removeEventListener("touchmove", onViewportChange);
      window.removeEventListener("scroll", onViewportChange, true);
      window.removeEventListener("resize", onViewportChange);
    };
  }, [rootRef, tooltipRef]);
}
