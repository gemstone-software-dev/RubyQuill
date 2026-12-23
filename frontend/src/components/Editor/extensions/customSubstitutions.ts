import { Extension, InputRule } from "@tiptap/core";
import type { CustomSubstitutionRule } from "@/api/types";

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function inCodeContext(editor: {
  isActive: (name: string | Record<string, unknown>, attrs?: Record<string, unknown>) => boolean;
  getAttributes: (name: string) => Record<string, unknown>;
}): boolean {
  if (editor.isActive("code") || editor.isActive("codeBlock")) return true;
  return editor.getAttributes("characterStyle").styleId === "code";
}

export const CustomSubstitutions = Extension.create<{
  rules: CustomSubstitutionRule[];
}>({
  name: "customSubstitutions",

  addOptions() {
    return {
      rules: [] as CustomSubstitutionRule[],
    };
  },

  addInputRules() {
    const editor = this.editor;
    return this.options.rules
      .filter((rule) => rule.enabled && rule.trigger.trim() && rule.replacement)
      .map(
        (rule) =>
          new InputRule({
            find: new RegExp(`${escapeRegex(rule.trigger)}$`),
            handler: ({ range, chain }) => {
              if (inCodeContext(editor)) return null;
              chain()
                .deleteRange(range)
                .insertContent(rule.replacement)
                .run();
            },
          })
      );
  },
});
