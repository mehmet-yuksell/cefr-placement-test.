import { describe, expect, it } from "vitest";

import { uiStrings } from "@/i18n/ui";

import { shortcutFor, type KeyLike } from "./shortcuts";

function key(k: string, extra: Partial<KeyLike> = {}): KeyLike {
  return { key: k, shiftKey: false, ctrlKey: false, altKey: false, metaKey: false, target: document.body, ...extra };
}

function element(html: string): HTMLElement {
  const host = document.createElement("div");
  host.innerHTML = html;
  const el = host.firstElementChild as HTMLElement;
  document.body.appendChild(el);
  return el;
}

describe("shortcutFor", () => {
  it("maps digits and letters to options and 5 to unsure", () => {
    expect(["1", "2", "3", "4"].map((k) => shortcutFor(key(k)))).toEqual([0, 1, 2, 3].map((index) => ({ kind: "choose", index })));
    expect(["a", "B", "c", "D"].map((k) => shortcutFor(key(k)))).toEqual([0, 1, 2, 3].map((index) => ({ kind: "choose", index })));
    expect(shortcutFor(key("5"))).toEqual({ kind: "unsure" });
    expect(shortcutFor(key("6"))).toBeNull();
    expect(shortcutFor(key("e"))).toBeNull();
  });

  it("uses Enter for next, and Backspace or Shift+Left for back (never plain arrows)", () => {
    expect(shortcutFor(key("Enter"))).toEqual({ kind: "next" });
    expect(shortcutFor(key("Backspace"))).toEqual({ kind: "back" });
    expect(shortcutFor(key("ArrowLeft", { shiftKey: true }))).toEqual({ kind: "back" });
    expect(shortcutFor(key("ArrowLeft"))).toBeNull();
    expect(shortcutFor(key("ArrowRight"))).toBeNull();
  });

  it("stays out of fields, modified keys and native button activation", () => {
    expect(shortcutFor(key("a", { target: element("<input />") }))).toBeNull();
    expect(shortcutFor(key("Backspace", { target: element("<textarea></textarea>") }))).toBeNull();
    expect(shortcutFor(key("1", { ctrlKey: true }))).toBeNull();
    expect(shortcutFor(key("Enter", { metaKey: true }))).toBeNull();
    expect(shortcutFor(key("Enter", { target: element("<button>Next</button>") }))).toBeNull();
    expect(shortcutFor(key("Enter", { target: element('<a href="/">x</a>') }))).toBeNull();
    // A radio option (Radix renders a button with role="radio") does not use Enter itself.
    expect(shortcutFor(key("Enter", { target: element('<button role="radio">A</button>') }))).toEqual({ kind: "next" });
    expect(shortcutFor(key("2", { target: element('<button role="radio">A</button>') }))).toEqual({ kind: "choose", index: 1 });
  });
});

describe("frontend-only strings", () => {
  it("define the same keys and placeholders in both languages", () => {
    expect(Object.keys(uiStrings.tr).sort()).toEqual(Object.keys(uiStrings.en).sort());
    for (const k of Object.keys(uiStrings.tr) as (keyof typeof uiStrings.tr)[]) {
      // Word order differs between the languages, so compare the placeholders as sets.
      const placeholders = (text: string) => [...(text.match(/\{\w+\}/g) ?? [])].sort();
      expect(placeholders(uiStrings.tr[k])).toEqual(placeholders(uiStrings.en[k]));
    }
  });
});
