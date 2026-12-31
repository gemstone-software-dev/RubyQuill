import { getMarkRange, type Editor } from "@tiptap/core";
import type { EditorState } from "@tiptap/pm/state";

/** Schemes accepted for manuscript hyperlinks (matches print compile). */
export const MANUSCRIPT_LINK_SCHEMES = [
  "http",
  "https",
  "mailto",
  "tel",
  "sms",
] as const;

export type ManuscriptLinkScheme = (typeof MANUSCRIPT_LINK_SCHEMES)[number];

export type ManuscriptLinkDraft = {
  href: string;
  text: string;
  editing: boolean;
};

const SCHEME_RE = /^([a-z][a-z0-9+.-]*):/i;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const HOST_RE =
  /^(?:www\.)?(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}(?::\d{1,5})?(?:[/?#].*)?$/i;
const BLOCKED_SCHEMES = new Set(["javascript", "data", "vbscript", "file"]);

function schemeOf(value: string): string {
  const match = value.match(SCHEME_RE);
  return match ? match[1].toLowerCase() : "";
}

function isAllowedScheme(scheme: string): scheme is ManuscriptLinkScheme {
  return (MANUSCRIPT_LINK_SCHEMES as readonly string[]).includes(scheme);
}

function validHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return (
      (url.protocol === "http:" || url.protocol === "https:") &&
      Boolean(url.hostname)
    );
  } catch {
    return false;
  }
}

/**
 * Normalize author input to an allowed href, or null if it cannot be a
 * manuscript link. Bare hosts become https; bare emails become mailto.
 */
export function normalizeManuscriptHref(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed || /\s/.test(trimmed)) return null;

  const scheme = schemeOf(trimmed);
  if (scheme) {
    if (BLOCKED_SCHEMES.has(scheme) || !isAllowedScheme(scheme)) return null;
    if (scheme === "http" || scheme === "https") {
      return validHttpUrl(trimmed) ? trimmed : null;
    }
    const rest = trimmed.slice(scheme.length + 1).trim();
    if (!rest) return null;
    if (scheme === "mailto") {
      const address = rest.split("?")[0] ?? "";
      return EMAIL_RE.test(address) ? `mailto:${rest}` : null;
    }
    return `${scheme}:${rest}`;
  }

  if (EMAIL_RE.test(trimmed)) return `mailto:${trimmed}`;
  if (HOST_RE.test(trimmed)) return `https://${trimmed}`;
  return null;
}

/** TipTap Link `isAllowedUri` helper: stored hrefs must already include a scheme. */
export function isAllowedManuscriptHref(url: string | undefined | null): boolean {
  if (!url) return false;
  const trimmed = url.trim();
  return Boolean(schemeOf(trimmed) && normalizeManuscriptHref(trimmed));
}

function linkMarkType(editor: Editor) {
  return editor.schema.marks.link ?? null;
}

function nodeBlocksLink(editor: Editor): boolean {
  return (
    editor.isActive("crossRef") ||
    editor.isActive("footnoteRef") ||
    editor.isActive("figure") ||
    editor.isActive("rqAnchor") ||
    editor.isActive("templateVar")
  );
}

export function isManuscriptLinkActive(editor: Editor): boolean {
  return !nodeBlocksLink(editor) && editor.isActive("link");
}

export function canOpenManuscriptLinkDialog(editor: Editor): boolean {
  return !nodeBlocksLink(editor);
}

function currentLinkRange(editor: Editor): { from: number; to: number } | null {
  const type = linkMarkType(editor);
  if (!type || !isManuscriptLinkActive(editor)) return null;
  const range = getMarkRange(editor.state.selection.$from, type);
  return range ?? null;
}

export function readManuscriptLinkDraft(editor: Editor): ManuscriptLinkDraft {
  const range = currentLinkRange(editor);
  if (range) {
    return {
      href: String(editor.getAttributes("link").href || ""),
      text: editor.state.doc.textBetween(range.from, range.to, " "),
      editing: true,
    };
  }
  const { from, to, empty } = editor.state.selection;
  return {
    href: "",
    text: empty ? "" : editor.state.doc.textBetween(from, to, " "),
    editing: false,
  };
}

export function applyManuscriptLink(
  editor: Editor,
  hrefRaw: string,
  textRaw: string
): boolean {
  if (!canOpenManuscriptLinkDialog(editor)) return false;
  const href = normalizeManuscriptHref(hrefRaw);
  if (!href) return false;

  const range = currentLinkRange(editor);
  const { from, to, empty } = editor.state.selection;
  const target = range ?? (empty ? null : { from, to });
  const currentText = target
    ? editor.state.doc.textBetween(target.from, target.to, " ")
    : "";
  const text = textRaw.trim() || currentText || href;

  if (target && text === currentText) {
    return editor
      .chain()
      .focus()
      .setTextSelection(target)
      .setLink({ href })
      .run();
  }

  if (target) {
    return editor
      .chain()
      .focus()
      .insertContentAt(target, {
        type: "text",
        text,
        marks: [{ type: "link", attrs: { href } }],
      })
      .run();
  }

  return editor
    .chain()
    .focus()
    .insertContent({
      type: "text",
      text,
      marks: [{ type: "link", attrs: { href } }],
    })
    .run();
}

export function unlinkManuscriptLink(editor: Editor): boolean {
  if (!isManuscriptLinkActive(editor)) return false;
  return editor.chain().focus().extendMarkRange("link").unsetLink().run();
}

/** Href of a manuscript link at `pos`, or null for xrefs / footnotes / plain text. */
export function manuscriptLinkHrefAt(
  state: EditorState,
  pos: number
): string | null {
  const { doc, schema } = state;
  const type = schema.marks.link;
  if (!type) return null;
  const $pos = doc.resolve(Math.max(0, Math.min(pos, doc.content.size)));
  if (
    $pos.parent.type.name === "crossRef" ||
    $pos.parent.type.name === "footnoteRef"
  ) {
    return null;
  }
  const marks = [
    ...$pos.marks(),
    ...($pos.nodeAfter?.marks ?? []),
    ...($pos.nodeBefore?.marks ?? []),
  ];
  const link = marks.find((mark) => mark.type === type);
  const href = link ? String(link.attrs.href || "") : "";
  return href || null;
}

export function openManuscriptHref(href: string): void {
  const safe = normalizeManuscriptHref(href);
  if (!safe) return;
  const anchor = document.createElement("a");
  anchor.href = safe;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  anchor.click();
}
