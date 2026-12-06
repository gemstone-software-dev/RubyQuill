import { Mark, mergeAttributes } from "@tiptap/core";
import {
  fontColorClass,
  normalizeFontColor,
  parseFontColorClass,
  type FontColorValue,
} from "@/lib/fontColors";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    fontColor: {
      setFontColor: (value: FontColorValue) => ReturnType;
      unsetFontColor: () => ReturnType;
    };
  }
}

export const FontColor = Mark.create({
  name: "fontColor",
  // Above Bold/Italic (100) so color wraps formatting marks in HTML.
  priority: 1000,

  addAttributes() {
    return {
      value: {
        default: null as string | null,
        parseHTML: (element) =>
          parseFontColorClass((element as HTMLElement).getAttribute("class")) ??
          normalizeFontColor((element as HTMLElement).style?.color),
        renderHTML: (attributes) => {
          const value = normalizeFontColor(attributes.value);
          if (!value) return {};
          const cls = fontColorClass(value);
          return cls ? { class: cls } : {};
        },
      },
    };
  },

  parseHTML() {
    const fromClassSpan = (el: HTMLElement | string) => {
      if (!(el instanceof HTMLElement)) return false;
      const value = parseFontColorClass(el.getAttribute("class"));
      return value ? { value } : false;
    };
    return [
      { tag: 'span[class*="theme_"]', getAttrs: fromClassSpan },
      { tag: 'span[class*="custom_color_"]', getAttrs: fromClassSpan },
      {
        style: "color",
        getAttrs: (value) => {
          if (typeof value !== "string") return false;
          const normalized = normalizeFontColor(value);
          return normalized ? { value: normalized } : false;
        },
      },
    ];
  },

  renderHTML({ HTMLAttributes }) {
    return ["span", mergeAttributes(HTMLAttributes), 0];
  },

  addCommands() {
    return {
      setFontColor:
        (value: FontColorValue) =>
        ({ commands }) => {
          const normalized = normalizeFontColor(value);
          if (!normalized) return commands.unsetMark(this.name);
          return commands.setMark(this.name, { value: normalized });
        },
      unsetFontColor:
        () =>
        ({ commands }) =>
          commands.unsetMark(this.name),
    };
  },
});
