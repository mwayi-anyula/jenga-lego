import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
import { I18nProvider } from "../i18n";
import { ToastProvider } from "../components/Toast";

const me = {
  id: 1, username: "admin", display_name: "Admin", role: "admin", is_active: true, can_import: true, can_upload: true,
  can_edit_catalog: true, language: "en", theme: "system", ui_mode: "full", has_password: true, must_change_password: false, created_at: "", last_login_at: null,
  permissions: { import: true, upload: true, edit_catalog: true, admin: true },
};
vi.mock("../lib/auth", () => ({ useMe: () => me, useAuth: () => ({ me, logout: async () => undefined }) }));

import SettingsPage from "../pages/Settings";

let location = "";
function LocationSpy() {
  location = useLocation().pathname;
  return null;
}

function renderAt(path: string) {
  globalThis.fetch = vi.fn(async () => new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } })) as typeof fetch;
  window.matchMedia = window.matchMedia || ((() => ({ matches: false, addEventListener() {}, removeEventListener() {} })) as never);
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nProvider userLanguage="en">
        <ToastProvider>
          <MemoryRouter initialEntries={[path]}>
            <LocationSpy />
            <Routes>
              <Route path="/settings/*" element={<SettingsPage />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </I18nProvider>
    </QueryClientProvider>,
  );
}

describe("settings navigation", () => {
  it("keeps tab URLs absolute when switching tabs", async () => {
    renderAt("/settings");
    await waitFor(() => expect(location).toBe("/settings/profile"));
    for (const [label, path] of [["Users", "/settings/users"], ["Backups", "/settings/backups"], ["Downloads", "/settings/downloads"], ["About", "/settings/about"], ["Profile", "/settings/profile"], ["Users", "/settings/users"]]) {
      fireEvent.click(screen.getByRole("link", { name: label }));
      await waitFor(() => expect(location).toBe(path));
    }
  });

  it("redirects unknown sub-paths to profile without looping", async () => {
    renderAt("/settings/profile/users/profile");
    await waitFor(() => expect(location).toBe("/settings/profile"));
  });
});
