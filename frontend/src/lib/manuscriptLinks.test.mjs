/**
 * URL normalize/validate for manuscript hyperlinks.
 * Run: node --test src/lib/manuscriptLinks.test.mjs
 * (needs a Node version that strips TypeScript types, 22.18 or later)
 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  isAllowedManuscriptHref,
  normalizeManuscriptHref,
} from "./manuscriptLinks.ts";

describe("normalizeManuscriptHref", () => {
  it("keeps allowed absolute URLs", () => {
    assert.equal(
      normalizeManuscriptHref("https://rubyquill.org"),
      "https://rubyquill.org"
    );
    assert.equal(
      normalizeManuscriptHref("  http://example.com/guide  "),
      "http://example.com/guide"
    );
    assert.equal(
      normalizeManuscriptHref("mailto:demo@example.com"),
      "mailto:demo@example.com"
    );
    assert.equal(
      normalizeManuscriptHref("tel:+1-555-123-4567"),
      "tel:+1-555-123-4567"
    );
    assert.equal(normalizeManuscriptHref("sms:+15551212"), "sms:+15551212");
  });

  it("adds https to bare hosts and mailto to bare emails", () => {
    assert.equal(
      normalizeManuscriptHref("example.com"),
      "https://example.com"
    );
    assert.equal(
      normalizeManuscriptHref("www.example.com/path"),
      "https://www.example.com/path"
    );
    assert.equal(
      normalizeManuscriptHref("editor@example.com"),
      "mailto:editor@example.com"
    );
  });

  it("rejects empty, blocked, and unknown schemes", () => {
    assert.equal(normalizeManuscriptHref(""), null);
    assert.equal(normalizeManuscriptHref("   "), null);
    assert.equal(normalizeManuscriptHref("javascript:alert(1)"), null);
    assert.equal(normalizeManuscriptHref("data:text/html,hi"), null);
    assert.equal(normalizeManuscriptHref("ftp://example.com"), null);
    assert.equal(normalizeManuscriptHref("not a url"), null);
    assert.equal(normalizeManuscriptHref("mailto:"), null);
    assert.equal(normalizeManuscriptHref("https://"), null);
  });
});

describe("isAllowedManuscriptHref", () => {
  it("accepts stored hrefs with allowed schemes", () => {
    assert.equal(isAllowedManuscriptHref("https://docs.rubyquill.org"), true);
    assert.equal(isAllowedManuscriptHref("mailto:demo@example.com"), true);
    assert.equal(isAllowedManuscriptHref("javascript:alert(1)"), false);
    assert.equal(isAllowedManuscriptHref(""), false);
  });
});
