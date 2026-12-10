import { qs, ApiError } from "../lib/api";

describe("api helpers", () => {
  it("builds query strings with arrays and skips empty values", () => {
    expect(qs({ q: "taxi", theme: ["Other", "Icons"], empty: "", none: null, page: 2 })).toBe("?q=taxi&theme=Other&theme=Icons&page=2");
    expect(qs({})).toBe("");
  });
  it("extracts error codes", () => {
    expect(new ApiError(409, { code: "duplicate_pdf" }).code).toBe("duplicate_pdf");
    expect(new ApiError(401, "invalid_credentials").code).toBe("invalid_credentials");
    expect(new ApiError(502, { code: "provider_error", detail: "HTTP 429" }).message_detail).toBe("HTTP 429");
  });
});
