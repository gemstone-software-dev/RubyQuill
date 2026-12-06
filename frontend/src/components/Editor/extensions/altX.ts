import { Extension } from "@tiptap/core";

function decodeToken(token: string): string | null {
  let codePoint: number | null = null;
  const entityHex = /^&#x([0-9a-f]{2,6});?$/i.exec(token);
  if (entityHex) codePoint = parseInt(entityHex[1], 16);

  if (codePoint == null) {
    const entityDec = /^&#([0-9]{2,7});?$/.exec(token);
    if (entityDec) codePoint = parseInt(entityDec[1], 10);
  }

  if (codePoint == null) {
    const prefixed = /^(?:u\+|u)([0-9a-f]{2,6})$/i.exec(token);
    if (prefixed) codePoint = parseInt(prefixed[1], 16);
  }

  if (codePoint == null && /^[0-9a-f]{2,6}$/i.test(token)) {
    codePoint = parseInt(token, 16);
  }

  if (codePoint == null) return null;
  if (codePoint < 0 || codePoint > 0x10ffff) return null;
  if (codePoint >= 0xd800 && codePoint <= 0xdfff) return null;
  try {
    return String.fromCodePoint(codePoint);
  } catch {
    return null;
  }
}

export const AltX = Extension.create({
  name: "altX",

  addKeyboardShortcuts() {
    const run = () => {
      const { state, view } = this.editor;
      const { empty, $from } = state.selection;
      if (!empty) return false;
      const before = $from.parent.textBetween(0, $from.parentOffset, "\0", "\0");
      const tokenMatch = /(\S+)$/.exec(before);
      if (!tokenMatch) return false;
      const token = tokenMatch[1];
      const decoded = decodeToken(token);
      if (!decoded) return false;
      const from = $from.pos - token.length;
      const tr = state.tr.insertText(decoded, from, $from.pos);
      view.dispatch(tr);
      return true;
    };
    return {
      "Alt-x": run,
      "Alt-X": run,
    };
  },
});
