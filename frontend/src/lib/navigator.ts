/** State of each box in the 1..N question navigator (mirrors the server's editing rules). */
export type BoxState = "current" | "answered" | "next" | "locked" | "upcoming";

export const CLICKABLE: ReadonlySet<BoxState> = new Set<BoxState>(["current", "answered", "next"]);

export interface NavigatorInput {
  length: number;
  answered: number;
  editableFrom: number;
  editableTo: number;
  viewPos: number;
}

export function navigatorStates({ length, answered, editableFrom, editableTo, viewPos }: NavigatorInput): BoxState[] {
  return Array.from({ length }, (_, i): BoxState => {
    if (i === viewPos) return "current";
    if (i >= editableFrom && i < editableTo) return "answered";
    if (i < answered) return "locked";
    if (i === answered) return "next";
    return "upcoming";
  });
}

/** Whether `position` may be shown: an editable earlier answer or the frontier. */
export function canView(position: number, input: Omit<NavigatorInput, "viewPos" | "length">): boolean {
  return position === input.answered || (position >= input.editableFrom && position < input.editableTo);
}
