// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { signedOutPathIsPublic } from "../RestApiClient";

describe("where a signed-out visitor may stay", () => {
  it("keeps public pages and sends the rest to sign-in", () => {
    for (const p of ["/welcome", "/faq", "/terms", "/api", "/login", "/error"]) {
      expect(signedOutPathIsPublic(p)).toBe(true);
    }
    expect(signedOutPathIsPublic("/folder/55")).toBe(false);
    expect(signedOutPathIsPublic("/apiary")).toBe(false);
    expect(signedOutPathIsPublic("/admin")).toBe(false);
  });
});
