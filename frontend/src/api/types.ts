export type ProjectSummary = {
  id: string;
  slug: string;
  title: string;
  path: string;
  custom_path?: boolean;
  shared?: boolean;
  owner?: string;
  updated_at?: string;
};

export type StyleExportMap = {
  docx_style: string;
  css_class: string;
  html_tag: string;
};

export type StyleAttrs = {
  font_family?: string;
  font_size_pt?: number;
  font_weight?: number;
  italic?: boolean;
  underline?: boolean;
  /** OpenType small-caps when the face has smcp; otherwise browser-synthesized. */
  small_caps?: boolean;
  /** Named token (red|green|…) or fixed #rrggbb. */
  color?: string;
  line_height?: number;
  space_before_em?: number;
  space_after_em?: number;
  align?: "left" | "center" | "right" | "justify";
  indent_em?: number;
  first_line_indent_em?: number;
};

export type NamedStyle = {
  name: string;
  builtin?: boolean;
  /** Compile chrome only — Style editor, not manuscript toolbar. */
  hidden?: boolean;
  based_on?: string | null;
  next_style?: string | null;
  attrs: StyleAttrs;
  export: StyleExportMap;
};

export type CustomStyles = {
  paragraph: Record<string, NamedStyle>;
  character: Record<string, NamedStyle>;
};

export type ProjectFontFace = {
  file: string;
  style: "normal" | "italic" | string;
  weight: string | number;
  variable?: boolean;
};

export type FontLicenseId =
  | "OFL-1.1"
  | "Apache-2.0"
  | "UFL-1.0"
  | "unknown"
  | string;

export type ProjectFont = {
  id: string;
  family: string;
  source: string;
  weights: number[];
  files: string[];
  faces?: ProjectFontFace[];
  variable?: boolean;
  /** OFL / Apache-2 / UFL when known; uploads may be unknown. */
  license?: FontLicenseId;
  /** True when the author acknowledged upload license responsibility. */
  license_ack?: boolean;
};

export type FootnoteMarkerStyle = "ordinal" | "symbol" | "id";

export type TypographyBuiltinKey =
  | "emDash"
  | "ellipsis"
  | "openDoubleQuote"
  | "closeDoubleQuote"
  | "openSingleQuote"
  | "closeSingleQuote"
  | "leftArrow"
  | "rightArrow"
  | "copyright"
  | "trademark"
  | "servicemark"
  | "registeredTrademark"
  | "oneHalf"
  | "plusMinus"
  | "notEqual"
  | "laquo"
  | "raquo"
  | "multiplication"
  | "superscriptTwo"
  | "superscriptThree"
  | "oneQuarter"
  | "threeQuarters";

export type TypographyBuiltinToggles = Partial<
  Record<TypographyBuiltinKey, boolean>
>;

export type CustomSubstitutionRule = {
  trigger: string;
  replacement: string;
  enabled: boolean;
};

export type TypographyPreferences = {
  builtin?: TypographyBuiltinToggles;
  custom?: CustomSubstitutionRule[];
};

export type UserPreferences = {
  typography?: TypographyPreferences;
  [key: string]: unknown;
};

export type DropCapScope = "none" | "chapters" | "major" | "all";

export type DropCaps = {
  scope: DropCapScope;
  lines: 2 | 3;
  /** null uses the body font. */
  font_family: string | null;
};

export type ProjectConfig = {
  id: string;
  slug: string;
  title: string;
  owner?: string;
  author?: string;
  shared?: boolean;
  custom_path?: boolean;
  custom_target_path?: string;
  footnote_placement?: string;
  footnote_marker_style?: FootnoteMarkerStyle;
  chapter_heading_format?:
    | "bare-number"
    | "chapter-number"
    | "title"
    | "chapter-number-title";
  drop_caps?: DropCaps;
  /** When true, docx/epub include font colors (HTML always does). */
  export_font_colors?: boolean;
  /** When true, compile prefixes figure captions with Figure 1, Figure 2, … */
  figure_caption_numbers?: boolean;
  /** DOCX writer mode. */
  docx_mode?: "manuscript" | "book_import";
  /** Manuscript body face: Times New Roman or Courier New. */
  docx_manuscript_font?: "times" | "courier";
  /** Book import scene-break alignment for Vellum or Atticus. */
  docx_scene_break?: "vellum" | "atticus";
  /** When true, DOCX compile subsets and embeds named style fonts. */
  docx_embed_fonts?: boolean;
  /** Shunn manuscript title-page contact block. */
  manuscript_legal_name?: string;
  manuscript_address?: string;
  manuscript_phone?: string;
  manuscript_email?: string;
  manuscript_pronouns?: string;
  manuscript_affiliations?: string;
  html_profile?: "book" | "blog";
  /** Mono emoji fallback (print / B&W). */
  emoji_font_mono?: string;
  /** Color emoji font used in the editor and color export. */
  emoji_font_color?: string;
  /** HTML (and later color docx/epub): auto | color | mono. */
  emoji_export?: "auto" | "color" | "mono";
  /** Export title; empty → project title at compile. */
  book_title?: string;
  /** Optional title-page subtitle; empty omits the line. */
  book_subtitle?: string;
  content_note?: string;
  /** Dedication text for EPUB front matter. */
  dedication?: string;
  /** Copyright holder only; template adds © and year. */
  copyright?: string;
  imprint_name?: string;
  isbn?: string;
  isbns?: { description?: string; isbn?: string }[];
  /** EPUB unique identifier minted on first EPUB compile. */
  epub_id?: string | null;
  edition?: string;
  printer_line?: string;
  imprint_logo?: string | null;
  /** Cover image path (`assets/images/…`) for EPUB. */
  cover_image?: string | null;
  /**
   * Major break ornament path (`assets/images/…`), or null for the stock
   * triple-quill SVG.
   */
  major_break_ornament?: string | null;
  /**
   * Default chapter header when chapter `header_image` is null
   * (`assets/images/…`), or null for none.
   */
  default_chapter_header_image?: string | null;
  compile_targets?: string[];
  /** Print interior trim, bleed, and color mode for the PDF path. */
  print?: {
    trim_id?: string;
    custom_width?: number;
    custom_height?: number;
    custom_unit?: "in" | "mm";
    bleed?: boolean;
    interior?: "mono" | "color";
    front_matter_folios?: "none" | "roman";
    folio_placement?: "bottom-center" | "bottom-outer" | "upper-outer";
    running_headers?: boolean;
    chapter_recto?: boolean;
    even_page_count?: boolean;
    scale_type_for_trim?: boolean;
    large_print?: boolean;
    url_mode?: "notes" | "markdown" | "inline";
    url_marker_style?: "alpha" | "roman";
    url_placement?: "end-of-chapter" | "back-matter";
    url_qr?: boolean;
    toc_tracking?: "auto" | "leaders" | "bands" | "none";
  };
  custom_styles?: CustomStyles;
  project_fonts?: ProjectFont[];
  typography?: TypographyPreferences;
  path?: string;
  [key: string]: unknown;
};

export type CompileJob = {
  id: string;
  project_slug: string;
  targets: string[];
  profile: string;
  status: "queued" | "running" | "done" | "error" | string;
  percent: number;
  message: string;
  artifact_name?: string | null;
  artifact_path?: string | null;
  warnings?: string[];
  error?: string | null;
  created_at?: string;
  updated_at?: string;
};

export type AssetImage = {
  name: string;
  path: string;
  size: number;
  url: string;
  /** Unix mtime seconds; used as a display cache-bust query. */
  mtime?: number;
};

/** A license, release, or receipt kept under the project's `rights/` folder. */
export type RightsFile = {
  name: string;
  path: string;
  size: number;
  url: string;
  /** Unix mtime seconds. */
  mtime: number;
  note: string;
  /** Set on upload when an HTML page was stored inside a zip. */
  wrapped_from?: string;
};

export type AssetOptimizeStrategy =
  | "raw_skip"
  | "lossless_png"
  | "palette_png"
  | "unchanged";

export type AssetOptimizeJob = {
  id: string;
  project_slug?: string;
  status: "queued" | "running" | "done" | "error" | string;
  percent: number;
  message: string;
  name?: string | null;
  bytes_in?: number | null;
  bytes_out?: number | null;
  strategy?: AssetOptimizeStrategy | string | null;
  image?: AssetImage | null;
  error?: string | null;
  created_at?: string;
  updated_at?: string;
};

export type CoreFont = {
  family: string;
  role: string;
};

export type LockInfo = {
  lock_id?: string;
  user_id: string;
  machine_name?: string;
  session_id: string;
  tab_id: string;
  acquired_at: string;
  heartbeat_at: string;
  yielded_to_req_id?: string | null;
  denied_req_id?: string | null;
  yield_git_sha?: string | null;
};

export type TreeNode = {
  id: string;
  type:
    | "manuscript"
    | "section"
    | "chapter"
    | "scene"
    | "break"
    | "trash"
    | "front_matter"
    | "back_matter"
    | "front_matter_epub"
    | "front_matter_format";
  title: string;
  status?: string;
  path?: string;
  meta_path?: string;
  meta?: Record<string, unknown>;
  word_count?: number;
  character_count?: number;
  /** Fixed front-matter role (title, copyright, dedication, content_note). */
  epub_role?: string;
  children?: TreeNode[];
};

export type ManuscriptTree = {
  project_slug: string;
  tree: TreeNode;
  front_matter?: TreeNode;
  back_matter?: TreeNode;
};

export type GitConflict = {
  local_sha: string | null;
  imported_sha: string | null;
  conflict_branch?: string | null;
};

export type OpenProjectResult = {
  mode: "read_write" | "read_only";
  owned_by_caller: boolean;
  message: string;
  lock: LockInfo;
  /** Caller's session id (browser cookie). */
  caller_session_id: string;
  /** Caller's tab id (sessionStorage); lock ownership key. */
  caller_tab_id: string;
  shared?: boolean;
  custom_path?: boolean;
  role?: "owner" | "editor" | string;
  git_conflict?: GitConflict | null;
  history_missing?: boolean;
  bundle_import?: {
    status: string;
    local_sha?: string | null;
    imported_sha?: string | null;
    conflict_branch?: string | null;
  } | null;
  tree: ManuscriptTree;
  chapter_edit?: ChapterEditPayload | null;
};

export type ChapterEditScene = {
  id: string;
  title: string;
  meta: Record<string, unknown>;
};

export type ChapterEditPayload = {
  chapter_id: string;
  chapter_title?: string;
  chapter_relpath?: string;
  body_html: string;
  original_order: string[];
  first_scene_id: string;
  last_scene_id: string;
  scenes: ChapterEditScene[];
  annotations: Annotation[];
  footnote_id_map?: Record<string, string>;
  recovery_steps: unknown[];
  resumed?: boolean;
};

export type CloudBackupConfig = {
  enabled?: boolean;
  endpoint?: string;
  region?: string;
  bucket?: string;
  prefix?: string;
  frequency?: string | number;
  frequency_seconds?: number;
  keep?: number;
  path_style?: boolean;
  /** True when managed credentials file has both keys (never returns secrets). */
  credentials_configured?: boolean;
};

export type CloudBackupResult = {
  status: "uploaded" | "skipped" | "disabled" | "error";
  detail?: string;
  key?: string;
};

export type AppConfig = {
  projects_dir: string;
  manuscripts_dir?: string;
  user_name: string;
  machine_name: string;
  instance_id?: string;
  session_cookie_name?: string;
  lock_stale?: string | number;
  lock_stale_seconds?: number;
  wal_checkpoint_interval?: string | number;
  wal_idle_flush?: string | number;
  wal_max_flush?: string | number;
  lock_request_timeout?: string | number;
  lock_sync_wait?: string | number;
  lock_heartbeat_disk?: string | number;
  /** Resolved seconds (API still returns these for runtime consumers). */
  wal_checkpoint_interval_seconds?: number;
  wal_idle_flush_seconds?: number;
  wal_max_flush_seconds?: number;
  lock_request_timeout_seconds?: number;
  lock_sync_wait_seconds?: number;
  lock_heartbeat_disk_seconds?: number;
  cloud_backup?: CloudBackupConfig;
  [key: string]: unknown;
};

export type LockRequest = {
  req_id: string;
  requester_user: string;
  requester_machine: string;
  requester_session_id: string;
  requester_tab_id: string;
  requested_at: string;
};

export type SceneMeta = {
  id: string;
  title: string;
  status: string;
  pov?: string | null;
  setting?: string | null;
  notes?: string;
  summary?: string;
  checkpoint_id?: string | null;
  word_count?: number;
  character_count?: number;
  token_count?: number;
  [key: string]: unknown;
};

export type CheckpointResult = {
  scene_id: string;
  checkpoint_id: string;
  title: string;
  html_path: string;
  word_count: number;
  character_count: number;
  token_count: number;
  wal?: unknown;
  git?: { committed: boolean; message: string; sha: string | null } | null;
};

export type RestoreReason = "save" | "close" | "compare" | "restore" | "yield";

export type RestorePoint = {
  id: string;
  created_at: string;
  created_by: string;
  reason: RestoreReason;
  git_sha: string;
  label: string | null;
  checkpoint_id?: string | null;
  word_count?: number | null;
  character_count?: number | null;
  token_count?: number | null;
};

export type SceneAtRestorePoint = {
  restore_point: RestorePoint;
  id: string;
  title: string;
  html: string;
  body_html: string;
  meta: SceneMeta;
};

export type RestoreSceneResult = {
  restore_point: RestorePoint;
  scene_id: string;
  title: string;
  body_html: string;
  checkpoint_id: string;
  word_count: number;
  character_count: number;
  token_count: number;
  source_restore_point_id: string;
};

export type SceneDocument = {
  id: string;
  title: string;
  html: string;
  body_html: string;
  meta: SceneMeta;
  html_path: string;
  meta_path: string;
  last_checkpoint_id?: string | null;
  recovery_steps: unknown[];
};

export type LoreCategory = "character" | "location" | "lore";

export type TrashItem = {
  id: string;
  trash_type: "scene" | "break" | "lore_card" | "image" | "rights";
  title: string;
  original_parent_title: string;
  deleted_at?: string;
  category?: LoreCategory;
  name?: string;
  ancestry?: { kind: string; title: string; id?: string }[];
};

export type TrashItemDetail = {
  id: string;
  trash_type: "scene" | "break";
  title: string;
  deleted_at?: string;
  original_parent_title?: string;
  body_html?: string;
  meta?: Record<string, unknown>;
};

export type LoreRelationship = {
  target_id: string;
  relation: string;
};

export type LoreCard = {
  id: string;
  category: LoreCategory;
  slug: string;
  name: string;
  aliases: string[];
  role: string;
  include_in_glossary: boolean;
  glossary_blurb: string;
  attributes: Record<string, string>;
  relationships: LoreRelationship[];
  description: string;
  backstory: string;
  timeline_overrides?: unknown[];
  token_count: number;
  trashed?: boolean;
  deleted_at?: string;
  original_relpath?: string;
};

export type LoreContextHit = {
  card: LoreCard;
  depth: number;
  tokens: number;
};

export type LoreContextResult = {
  scene_id: string;
  max_depth: number;
  max_token_budget: number;
  tokens_used: number;
  hits: LoreContextHit[];
};

export type SpellcheckMiss = {
  word: string;
  suggestions: string[];
};

export type SpellcheckResult = {
  misspelled: SpellcheckMiss[];
};

export type AnnotationAnchor = {
  from: number;
  to: number;
  quote: string;
  prefix: string;
  suffix: string;
};

export type Annotation = {
  version: number;
  id: string;
  review_id: string | null;
  scene_id: string;
  kind: string;
  author_id: string;
  author_display: string;
  created_at: string;
  updated_at: string;
  body: string;
  resolved: boolean;
  resolved_at: string | null;
  resolved_by: string | null;
  parent_id: string | null;
  anchor: AnnotationAnchor;
};
