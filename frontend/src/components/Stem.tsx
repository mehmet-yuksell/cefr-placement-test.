import type { Question } from "@/lib/api";

/** Renders a stem from server-side parts: plain text, [segments] (error identification) and ___ gaps. */
export function Stem({ parts }: { parts: Question["stem"] }) {
  return (
    <>
      {parts.map((part, index) => {
        if (part.kind === "segment") {
          return (
            <span key={index} className="segment-mark">
              {part.text}
            </span>
          );
        }
        if (part.kind === "gap") return <span key={index} className="gap-mark" aria-label="blank" role="img" />;
        return <span key={index}>{part.text}</span>;
      })}
    </>
  );
}

/** Splits a stored stem string into the same parts (for the review of missed items). */
export function stemFromText(text: string): Question["stem"] {
  const parts: Question["stem"] = [];
  const pattern = /\[([^[\]]+)\]|_{3,}/g;
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index;
    if (start > cursor) parts.push({ kind: "text", text: text.slice(cursor, start) });
    const segment = match[1];
    parts.push(segment !== undefined ? { kind: "segment", text: segment } : { kind: "gap", text: "" });
    cursor = start + match[0].length;
  }
  if (cursor < text.length) parts.push({ kind: "text", text: text.slice(cursor) });
  return parts;
}
