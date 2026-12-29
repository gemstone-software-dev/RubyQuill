/**
 * Types text through the real Tiptap input-rule plugins.
 * Run: node --test src/components/Editor/extensions/smartApostrophe.test.mjs
 * (needs a Node version that strips TypeScript types, 22.18 or later)
 */
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { commands, inputRulesPlugin } from "@tiptap/core";
import {
  closeDoubleQuote,
  closeSingleQuote,
  openDoubleQuote,
  openSingleQuote,
} from "@tiptap/extension-typography";
import { Schema } from "@tiptap/pm/model";
import { EditorState } from "@tiptap/pm/state";
import { smartApostropheRules } from "./smartApostrophe.ts";

const schema = new Schema({
  nodes: {
    doc: { content: "paragraph+" },
    paragraph: { content: "text*" },
    text: {},
  },
  marks: { bold: {} },
});

const BACKSPACE = "\b";

function typeText(text, { bold = false } = {}) {
  const editor = { extensionManager: { commands: {} }, options: {} };
  const plugins = [
    [openDoubleQuote(), closeDoubleQuote(), openSingleQuote(), closeSingleQuote()],
    smartApostropheRules(),
  ].map((rules) => inputRulesPlugin({ editor, rules }));
  const view = {
    composing: false,
    state: EditorState.create({ schema, plugins }),
    dispatch(tr) {
      this.state = this.state.apply(tr);
    },
  };
  editor.view = view;
  Object.defineProperty(editor, "state", { get: () => view.state });
  if (bold) view.dispatch(view.state.tr.addStoredMark(schema.marks.bold.create()));

  for (const ch of text) {
    if (ch === BACKSPACE) {
      // Commands write to one shared state.tr, as Tiptap's CommandManager does.
      const tr = view.state.tr;
      const state = Object.create(view.state, { tr: { value: tr } });
      assert.ok(commands.undoInputRule()({ state, dispatch: () => {} }));
      view.dispatch(tr);
      continue;
    }
    const { from, to } = view.state.selection;
    const handled = plugins.some((p) =>
      p.props.handleTextInput.call(p, view, from, to, ch)
    );
    if (!handled) view.dispatch(view.state.tr.insertText(ch, from, to));
  }
  return view.state.doc;
}

const typed = (text) => typeText(text).textContent;

describe("smartApostrophe", () => {
  const cases = [
    // Leading apostrophes
    ["'25", "’25"],
    ["a '25 Bolt", "a ’25 Bolt"],
    ["the '90s, man", "the ’90s, man"],
    ["('98)", "(’98)"],
    ["\"'25 was good\"", "“’25 was good”"],
    ["give 'em hell", "give ’em hell"],
    ["'Tis so", "’Tis so"],
    // Real single quotes stay open
    ["'1984' is", "‘1984’ is"],
    ["'100 people'", "‘100 people’"],
    ["'15th floor'", "‘15th floor’"],
    ["'10,000 men'", "‘10,000 men’"],
    ["'98.6'", "‘98.6’"],
    ["'5 more'", "‘5 more’"],
    ["'Emily' said", "‘Emily’ said"],
    // Mid-word apostrophes stay put
    ["don't", "don’t"],
    ["2'25", "2’25"],
    ["5'100", "5’100"],
  ];
  for (const [input, expected] of cases) {
    it(`${input} → ${expected}`, () => assert.equal(typed(input), expected));
  }

  it("Backspace right after the swap restores the opening quote", () => {
    assert.equal(
      typed(`'25${BACKSPACE} people came,' he said`),
      "‘25 people came,’ he said"
    );
  });

  it("keeps the marks on the quote", () => {
    const doc = typeText("'25", { bold: true });
    assert.equal(doc.textContent, "’25");
    assert.equal(doc.firstChild.childCount, 1);
    assert.equal(doc.firstChild.firstChild.marks[0].type.name, "bold");
  });
});
