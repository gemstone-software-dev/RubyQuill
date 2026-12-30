/**
 * Context-sensitive help → Sphinx manual under /help/.
 * Anchors match Sphinx labels: `_help_foo_bar` → `#help-foo-bar`.
 */

export type HelpTopic =
  | "index"
  | "getting_started"
  | "ide_layout"
  | "binder"
  | "editor"
  | "restore_points"
  | "styles_in_editor"
  | "footnotes"
  | "story_bible"
  | "spellcheck"
  | "app_settings"
  | "install"
  | "settings"
  | "settings_general"
  | "settings_export"
  | "settings_msword"
  | "settings_chapter"
  | "settings_styles"
  | "settings_fonts"
  | "settings_emoji"
  | "settings_footnotes"
  | "settings_substitutions"
  | "compile"
  | "compile_large_print"
  | "backup"
  | "sessions"
  | "shortcuts"
  | "troubleshooting"
  | "cloud_shared";

const HELP_MAP: Record<HelpTopic, string> = {
  index: "/help/index.html#help-index",
  getting_started: "/help/getting_started.html#help-getting-started",
  ide_layout: "/help/getting_started.html#help-ide-layout",
  binder: "/help/binder.html#help-binder",
  editor: "/help/editor.html#help-editor",
  restore_points: "/help/editor.html#help-restore-points",
  styles_in_editor: "/help/editor.html#help-styles-in-editor",
  footnotes: "/help/editor.html#help-footnotes",
  story_bible: "/help/story_bible.html#help-story-bible",
  spellcheck: "/help/spellcheck.html#help-spellcheck",
  app_settings: "/help/app_settings.html#help-app-settings",
  install: "/help/install.html#help-install",
  settings: "/help/project_settings.html#help-settings",
  settings_general: "/help/project_settings.html#help-settings-general",
  settings_export: "/help/project_settings.html#help-settings-export",
  settings_msword: "/help/project_settings.html#help-settings-msword",
  settings_chapter: "/help/project_settings.html#help-settings-chapter",
  settings_styles: "/help/project_settings.html#help-settings-styles",
  settings_fonts: "/help/project_settings.html#help-settings-fonts",
  settings_emoji: "/help/project_settings.html#help-settings-emoji",
  settings_footnotes: "/help/project_settings.html#help-settings-footnotes",
  settings_substitutions:
    "/help/project_settings.html#help-settings-substitutions",
  compile: "/help/compile_export.html#help-compile",
  compile_large_print: "/help/compile_export.html#help-compile-large-print",
  backup: "/help/backup_restore.html#help-backup",
  sessions: "/help/sessions.html#help-sessions",
  shortcuts: "/help/shortcuts.html#help-shortcuts",
  troubleshooting: "/help/troubleshooting.html#help-troubleshooting",
  cloud_shared: "/help/cloud_shared.html#help-cloud-shared",
};

const SETTINGS_TAB_TOPICS = {
  general: "settings_general",
  export: "settings_export",
  msword: "settings_msword",
  chapter: "settings_chapter",
  styles: "settings_styles",
  fonts: "settings_fonts",
  emoji: "settings_emoji",
  footnotes: "settings_footnotes",
  substitutions: "settings_substitutions",
} as const satisfies Record<string, HelpTopic>;

export type SettingsHelpTab = keyof typeof SETTINGS_TAB_TOPICS;

export function helpTopicForSettingsTab(tab: SettingsHelpTab): HelpTopic {
  return SETTINGS_TAB_TOPICS[tab];
}

export function helpUrl(topic: HelpTopic): string {
  return HELP_MAP[topic] ?? HELP_MAP.index;
}

/** Open the user manual in a new tab at the given topic. */
export function openHelp(topic: HelpTopic = "index"): void {
  window.open(helpUrl(topic), "_blank", "noopener,noreferrer");
}

/** Open the third-party license texts in a new tab. */
export function openLicenses(): void {
  window.open("/licenses/", "_blank", "noopener,noreferrer");
}
