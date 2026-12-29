import { Extension, InputRule } from "@tiptap/core";

const OPEN = "\u2018";
const APOSTROPHE = "\u2019";

/** Swap one quote inside the match, keeping whatever marks it already has. */
function swapQuote(find: RegExp, from: string, to: string): InputRule {
  return new InputRule({
    find,
    handler: ({ state, range, match }) => {
      const pos = range.from + match[0].indexOf(from);
      const marks = state.doc.nodeAt(pos)?.marks;
      state.tr.replaceWith(pos, pos + 1, state.schema.text(to, marks));
    },
  });
}

/**
 * Typography picks a quote from the character before it, so a leading
 * apostrophe ('25, 'em) always opens a quote. These rules correct it once the
 * following characters show what it is.
 */
export function smartApostropheRules(): InputRule[] {
  return [
    // '25, '90s
    swapQuote(/\u2018\d\d$/, OPEN, APOSTROPHE),
    // Not a two-digit year after all: '1984', '15th', '10,000', '98.6'
    swapQuote(
      /(?<![\p{L}\p{N}])\u2019\d\d(?:\d|[.,:]\d|%|st|nd|rd|th)$/u,
      APOSTROPHE,
      OPEN
    ),
    swapQuote(
      /\u2018(?:em|til|tis|twas|twere|twill|twould|bout)[^\p{L}\p{N}]$/iu,
      OPEN,
      APOSTROPHE
    ),
  ];
}

export const SmartApostrophe = Extension.create<{ enabled: boolean }>({
  name: "smartApostrophe",

  addOptions() {
    return { enabled: true };
  },

  addInputRules() {
    return this.options.enabled ? smartApostropheRules() : [];
  },
});
