import type { I18n } from "@/i18n";

import { ApiError, NETWORK_ERROR } from "./api";

/** A localised, user-facing sentence for any error (API problems are mapped by their stable `code`). */
export function errorMessage(error: unknown, t: I18n["t"]): string {
  if (!(error instanceof ApiError)) return t("err_generic");
  switch (error.code) {
    case NETWORK_ERROR:
    case "upstream-unavailable":
      return t("err_network");
    case "invalid-identity":
      return t("invalid_identity");
    case "invalid-credential":
      return t("google_failed");
    case "identity-provider-unavailable":
      return t("google_unavailable");
    case "session-expired":
      return t("err_session_expired");
    case "authentication-failed":
    case "session-not-found":
      return t("err_session_lost");
    case "rate-limited": {
      const retry = error.problem.retry_after_s;
      return t("err_rate_limited", { s: typeof retry === "number" ? retry : 60 });
    }
    case "concurrent-modification":
    case "precondition-failed":
      return t("err_conflict");
    case "invalid-stage-transition":
      return t("err_unreached");
    case "session-unrecoverable":
      return t("resume_failed");
    case "permission-denied":
      return t("resume_other_browser");
    default:
      return t("err_generic");
  }
}
