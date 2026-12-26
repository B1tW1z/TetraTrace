// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { escapeHtml, highlight, renderInline, matches, slugify } from "../richText";

describe("richText", () => {
  it("escapes HTML before adding any markup", () => {
    expect(escapeHtml(`<img src=x onerror="alert(1)">&'`)).toBe(
      "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;&amp;&#39;"
    );
    expect(renderInline("**<script>x</script>**")).toBe("<strong>&lt;script&gt;x&lt;/script&gt;</strong>");
  });

  it("renders **bold** and `code`", () => {
    expect(renderInline("Use **Upload** or `admin.py`")).toBe(
      "Use <strong>Upload</strong> or <code>admin.py</code>"
    );
  });

  it("highlights every hit, case-insensitively, without breaking entities", () => {
    expect(highlight("Evidence & more evidence", "evidence")).toBe(
      "<mark>Evidence</mark> &amp; more <mark>evidence</mark>"
    );
    expect(highlight("a & b", "amp")).toBe("a &amp; b");
    expect(highlight("1+1 (a.b)", "(a.b)")).toBe("1+1 <mark>(a.b)</mark>");
  });

  it("matches on plain text and treats an empty query as a match", () => {
    expect(matches("Use **Upload** now", "upload now")).toBe(true);
    expect(matches("anything", "  ")).toBe(true);
    expect(matches("anything", "nothing")).toBe(false);
  });

  it("slugifies questions", () => {
    expect(slugify("How do I upload evidence?")).toBe("how-do-i-upload-evidence");
  });
});
