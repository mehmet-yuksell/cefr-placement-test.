/** State of each box in the 1..N question navigator (mirrors the server's navigation rules). */
export type BoxState = "current" | "answered" | "open" | "upcoming";

/** Every served question can be opened; only later parts, not selected yet, cannot. */
export const CLICKABLE: ReadonlySet<BoxState> = new Set<BoxState>(["current", "answered", "open"]);

export interface NavigatorInput {
  length: number;
  /** The served positions, in order (the closed parts and the whole open part). */
  served: readonly { answered: boolean }[];
  viewPos: number;
}

export function navigatorStates({ length, served, viewPos }: NavigatorInput): BoxState[] {
  return Array.from({ length }, (_, i): BoxState => {
    if (i === viewPos) return "current";
    const position = served[i];
    if (position === undefined) return "upcoming";
    return position.answered ? "answered" : "open";
  });
}

/** Whether `position` may be shown: any served question. */
export function canView(position: number, served: readonly unknown[]): boolean {
  return position >= 0 && position < served.length;
}
