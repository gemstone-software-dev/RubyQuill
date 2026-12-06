import { Extension, textInputRule } from "@tiptap/core";
import type { CustomSubstitutionRule } from "@/api/types";

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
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
    return this.options.rules
      .filter((rule) => rule.enabled && rule.trigger.trim() && rule.replacement)
      .map((rule) =>
        textInputRule({
          find: new RegExp(`${escapeRegex(rule.trigger)}$`),
          replace: rule.replacement,
        })
      );
  },
});
