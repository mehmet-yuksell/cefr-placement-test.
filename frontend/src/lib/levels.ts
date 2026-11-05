export const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"] as const;
export type Level = (typeof LEVELS)[number];

export const LEVEL_COLORS: Record<Level, string> = {
  A1: "#0ea5e9",
  A2: "#06b6d4",
  B1: "#10b981",
  B2: "#6366f1",
  C1: "#8b5cf6",
  C2: "#d946ef",
};

export function levelColor(level: string | null | undefined): string {
  return level && level in LEVEL_COLORS ? LEVEL_COLORS[level as Level] : "#cbd5e1";
}
