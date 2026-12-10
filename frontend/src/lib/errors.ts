import { ApiError } from "./api";
import type { MessageKey } from "../i18n";

export function errorMessage(e: unknown, t: (k: MessageKey, v?: Record<string, string | number>) => string): string {
  if (e instanceof ApiError) {
    if (e.status === 0) return e.code === "aborted" ? t("up.status.cancelled") : t("err.network");
    if (e.status === 403) return t("err.permission");
    if (e.code === "duplicate_pdf" && e.detail && typeof e.detail === "object") {
      const d = e.detail as { name?: string; set_number?: string };
      return t("err.duplicate", { name: d.name ?? "", number: d.set_number ?? "" });
    }
    if (e.code === "set_exists") return t("err.setExists");
    if (e.code === "username_taken") return t("users.taken");
    if (e.code === "last_admin") return t("users.lastAdmin");
    if (e.code === "validation_error") return t("err.validation");
    if (e.code === "provider_error") return t("disc.providerError", { detail: e.message_detail });
    return e.message_detail || `${t("common.error")} (${e.code})`;
  }
  return t("common.error");
}
