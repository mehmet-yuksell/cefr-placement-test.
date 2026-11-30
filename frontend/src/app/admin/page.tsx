"use client";

import { Download, LogOut } from "lucide-react";
import { useCallback, useEffect, useState, type SyntheticEvent } from "react";

import { TopBar } from "@/components/TopBar";
import { useI18n, type MessageKey } from "@/i18n";
import { api, ApiError, type AdminSessions, type Exposure } from "@/lib/api";
import { errorMessage } from "@/lib/problems";

const PAGE = 50;
// Admin tokens live only in memory: a reload signs the operator out.

export default function AdminPage() {
  const { t, lang } = useI18n();
  const [token, setToken] = useState<string | null>(null);
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sessions, setSessions] = useState<AdminSessions | null>(null);
  const [exposure, setExposure] = useState<Exposure[]>([]);
  const [offset, setOffset] = useState(0);

  const load = useCallback(
    async (current: string, from: number) => {
      try {
        const [page, items] = await Promise.all([api.adminSessions(current, PAGE, from), api.adminExposure(current)]);
        setSessions(page);
        setExposure(items);
        setOffset(from);
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 401) setToken(null);
        setError(errorMessage(caught, t));
      }
    },
    [t],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (token) void load(token, 0);
  }, [token, load]);

  async function login(event: SyntheticEvent) {
    event.preventDefault();
    setError(null);
    try {
      const issued = await api.adminLogin(password);
      setPassword("");
      setToken(issued.token);
    } catch (caught) {
      setError(caught instanceof ApiError && caught.status === 401 ? t("admin_wrong") : errorMessage(caught, t));
    }
  }

  async function exportCsv(kind: "sessions" | "responses") {
    if (!token) return;
    const blob = await api.adminExport(token, kind);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${kind}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }

  const date = (iso: string | null) => (iso ? new Date(iso).toLocaleString(lang === "tr" ? "tr-TR" : "en-GB") : "–");

  return (
    <>
      <TopBar />
      <main id="main" className="mt-6">
        <h1 className="mb-4 text-2xl font-extrabold text-ink">{t("admin_title")}</h1>
        {error && (
          <p role="alert" className="mb-4 rounded-xl bg-danger-soft px-4 py-3 font-semibold text-danger">
            {error}
          </p>
        )}
        {!token ? (
          <form onSubmit={(event) => void login(event)} className="card max-w-md p-6">
            <label htmlFor="password" className="mb-1.5 block font-semibold">
              {t("admin_password")}
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              className="input"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <button type="submit" className="btn-primary mt-4 w-full" disabled={!password}>
              {t("admin_login")}
            </button>
          </form>
        ) : (
          <>
            <div className="mb-4 flex flex-wrap gap-2">
              <button type="button" className="btn-secondary" onClick={() => void exportCsv("sessions")}>
                <Download aria-hidden className="h-4 w-4" />
                {t("admin_csv_sessions")}
              </button>
              <button type="button" className="btn-secondary" onClick={() => void exportCsv("responses")}>
                <Download aria-hidden className="h-4 w-4" />
                {t("admin_csv_responses")}
              </button>
              <button type="button" className="btn-ghost ml-auto" onClick={() => setToken(null)}>
                <LogOut aria-hidden className="h-4 w-4" />
                {t("admin_logout")}
              </button>
            </div>
            <p className="note mb-3">{t("admin_privacy")}</p>
            <section className="card overflow-x-auto p-4">
              <h2 className="mb-3 font-bold">{t("admin_sessions", { n: sessions?.total ?? 0 })}</h2>
              {sessions && sessions.sessions.length > 0 ? (
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead className="text-muted">
                    <tr>
                      {(["col_user", "col_started", "col_attempt", "col_status", "col_level", "col_score"] as const).map((key) => (
                        <th key={key} scope="col" className="border-b border-line py-2 pr-3 font-semibold">
                          {t(key)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {sessions.sessions.map((row) => (
                      <tr key={row.session_id} className="border-b border-line/60">
                        <td className="py-2 pr-3 font-mono">{row.user_hash_prefix}…</td>
                        <td className="py-2 pr-3">{date(row.started_at)}</td>
                        <td className="py-2 pr-3">{row.attempt_no}</td>
                        <td className="py-2 pr-3">{t(`status_${row.status}` as MessageKey)}</td>
                        <td className="py-2 pr-3 font-bold">{row.level ?? "–"}</td>
                        <td className="py-2 pr-3">{row.scaled_score ?? "–"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-muted">{t("admin_no_data")}</p>
              )}
              {sessions && sessions.total > PAGE && (
                <div className="mt-3 flex items-center gap-3">
                  <button type="button" className="btn-secondary min-h-9" disabled={offset === 0} onClick={() => void load(token, offset - PAGE)}>
                    {t("admin_prev")}
                  </button>
                  <span className="text-sm text-muted">
                    {t("admin_page", { start: offset + 1, end: Math.min(offset + PAGE, sessions.total), total: sessions.total })}
                  </span>
                  <button
                    type="button"
                    className="btn-secondary min-h-9"
                    disabled={offset + PAGE >= sessions.total}
                    onClick={() => void load(token, offset + PAGE)}
                  >
                    {t("admin_next")}
                  </button>
                </div>
              )}
            </section>
            <section className="card mt-4 overflow-x-auto p-4">
              <h2 className="mb-3 font-bold">{t("admin_exposure")}</h2>
              <table className="w-full text-left text-sm">
                <thead className="text-muted">
                  <tr>
                    {(["col_item", "col_count", "col_rate"] as const).map((key) => (
                      <th key={key} scope="col" className="border-b border-line py-2 pr-3 font-semibold">
                        {t(key)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {exposure.map((row) => (
                    <tr key={row.item_id} className="border-b border-line/60">
                      <td className="py-1.5 pr-3 font-mono">{row.item_id}</td>
                      <td className="py-1.5 pr-3">{row.count}</td>
                      <td className="py-1.5 pr-3">{row.rate === null ? "–" : `${Math.round(row.rate * 100)}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          </>
        )}
      </main>
    </>
  );
}
