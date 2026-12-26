// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { KEY_PLACEHOLDER, RECIPES, quickStart, recipeScript, recipeSetup } from "../recipes";
import { highlightShell } from "../CodeBlock.vue";
import { tokenExpiry } from "../session";

describe("recipes", () => {
  it("fills the server URL and key into the quick start", () => {
    const code = quickStart({ url: "http://tt.local:8710", key: "abc.def.ghi" });
    expect(code).toContain('export TT_URL="http://tt.local:8710"');
    expect(code).toContain('export TT_API_KEY="abc.def.ghi"');
    expect(code).toContain('-H "x-openrelik-refresh-token: $TT_API_KEY"');
    expect(code).toContain('"$API/users/me/" -H "x-openrelik-access-token: $TOKEN"');
  });

  it("uses a placeholder until there is a key", () => {
    expect(quickStart()).toContain(`export TT_API_KEY="${KEY_PLACEHOLDER}"`);
    expect(recipeSetup()).toContain("tt_token()");
  });

  it("covers the documented flow, each step with a unique id", () => {
    expect(RECIPES.map((r) => r.id)).toEqual([
      "open-case",
      "upload",
      "run-template",
      "wait",
      "pdf",
      "timeline",
      "custody",
      "export",
      "assistant",
      "clean-up",
    ]);
    for (const recipe of RECIPES) {
      expect(recipe.title).toBeTruthy();
      expect(recipe.intro).toBeTruthy();
      expect(recipe.code).toContain("x-openrelik-access-token: $TOKEN");
      // Nothing that a shell would read as a redirect placeholder.
      expect(recipe.code).not.toMatch(/<[a-z_]+>/i);
    }
  });

  it("only ever creates and deletes the test case", () => {
    expect(RECIPES[0].code).toContain('"display_name": "API docs test"');
    const deletes = RECIPES.filter((r) => r.code.includes("-X DELETE"));
    expect(deletes.map((r) => r.id)).toEqual(["clean-up"]);
    expect(deletes[0].code).toContain('"$API/folders/$CASE"');
  });

  it("joins into one runnable script", () => {
    const script = recipeScript({ key: "k" });
    expect(script.startsWith("#!/usr/bin/env bash\n")).toBe(true);
    for (const recipe of RECIPES) expect(script).toContain(recipe.code);
    expect(script.indexOf("tt_token\n")).toBeLessThan(script.indexOf("CASE=$("));
  });
});

describe("highlightShell", () => {
  it("escapes first and marks comments, variables and commands", () => {
    const html = highlightShell('curl -s "$API/x" # <b>note</b>\nexport A=1');
    expect(html).toContain('<span class="k">curl</span>');
    expect(html).toContain('<span class="v">$API</span>');
    expect(html).toContain('<span class="c"># &lt;b&gt;note&lt;/b&gt;</span>');
    expect(html).toContain('<span class="k">export</span>');
    expect(html).not.toContain("<b>");
  });

  it("never lets code become markup", () => {
    const html = highlightShell(`echo "<img src=x onerror=alert(1)>" '$X'`);
    expect(html).not.toContain("<img");
    expect(html).toContain("&lt;img");
    expect(html).toContain("&#39;");
  });

  it("does not treat a shebang as a comment", () => {
    expect(highlightShell("#!/usr/bin/env bash")).not.toContain('class="c"');
  });
});

describe("tokenExpiry", () => {
  it("reads exp from a JWT", () => {
    const payload = btoa(JSON.stringify({ exp: 1798920846 })).replace(/=+$/, "");
    expect(tokenExpiry(`h.${payload}.s`).toISOString()).toBe("2027-01-02T20:14:06.000Z");
    expect(tokenExpiry("not-a-jwt")).toBeNull();
  });
});
