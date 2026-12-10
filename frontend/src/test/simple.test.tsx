import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
import { I18nProvider } from "../i18n";

const me = {
  id: 2, username: "mia", display_name: "Mia", role: "child", is_active: true, can_import: false, can_upload: false,
  can_edit_catalog: false, language: "en", theme: "system", ui_mode: "simple", has_password: false, must_change_password: false, created_at: "", last_login_at: null,
  permissions: { import: false, upload: false, edit_catalog: false, admin: false },
};
vi.mock("../lib/auth", () => ({ useMe: () => me, useAuth: () => ({ me, logout: async () => undefined }) }));

import SimplePage from "../pages/Simple";

const booklets = [
  { manual_id: 7, set_id: 2, set_number: "1002", set_name: "Fire Truck", image: null, booklet_number: 1, booklet_count: 1, page: 5, page_count: 20, last_activity: "2026-12-10T10:00:00" },
  { manual_id: 3, set_id: 1, set_number: "1001", set_name: "Castle", image: null, booklet_number: 1, booklet_count: 2, page: null, page_count: 30, last_activity: null },
  { manual_id: 4, set_id: 1, set_number: "1001", set_name: "Castle", image: null, booklet_number: 2, booklet_count: 2, page: null, page_count: 30, last_activity: null },
];

let location = "";
function LocationSpy() {
  location = useLocation().pathname;
  return null;
}

describe("simple interface", () => {
  it("shows recently built booklets first and opens the PDF in one tap", async () => {
    globalThis.fetch = vi.fn(async () => new Response(JSON.stringify(booklets), { status: 200, headers: { "Content-Type": "application/json" } })) as typeof fetch;
    render(
      <QueryClientProvider client={new QueryClient()}>
        <I18nProvider userLanguage="en">
          <MemoryRouter initialEntries={["/"]}>
            <LocationSpy />
            <Routes>
              <Route path="*" element={<SimplePage />} />
            </Routes>
          </MemoryRouter>
        </I18nProvider>
      </QueryClientProvider>,
    );
    const tiles = await screen.findAllByRole("button", { name: /Fire Truck|Castle/ });
    expect(tiles.map((b) => b.getAttribute("aria-label"))).toEqual(["Fire Truck", "Castle, Booklet 1", "Castle, Booklet 2"]);
    expect(screen.getByText("Recently built")).toBeTruthy();
    expect(screen.getByText("Page 5")).toBeTruthy();
    // Children get no switch back to the full interface.
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    expect(screen.queryByText("Full view")).toBeNull();
    fireEvent.click(tiles[2]);
    await waitFor(() => expect(location).toBe("/read/4"));
  });
});
