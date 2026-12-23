/** Closed placeholder catalog for compile-time <$name> tokens. */

export type TemplateVarDef = {
  name: string;
  label: string;
  group: "project" | "glossary" | "page";
};

export const TEMPLATE_VARS: TemplateVarDef[] = [
  { name: "title", label: "Title", group: "project" },
  { name: "subtitle", label: "Subtitle", group: "project" },
  { name: "author", label: "Author", group: "project" },
  { name: "content_note", label: "Content note", group: "project" },
  { name: "copyright", label: "Copyright", group: "project" },
  { name: "imprint", label: "Imprint", group: "project" },
  { name: "isbn", label: "ISBN", group: "project" },
  { name: "edition", label: "Edition", group: "project" },
  { name: "printer_line", label: "Printer line", group: "project" },
  { name: "glossary.characters", label: "Glossary: characters", group: "glossary" },
  { name: "glossary.locations", label: "Glossary: locations", group: "glossary" },
  { name: "glossary.lore", label: "Glossary: lore", group: "glossary" },
];

export function templateVarDisplay(name: string): string {
  return `<$${name}>`;
}
