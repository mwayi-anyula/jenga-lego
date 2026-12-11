export type Role = "admin" | "standard" | "child";
export type Ownership = "not_owned" | "owned" | "wishlist";
export type BuildStatus = "not_started" | "building" | "completed" | "partial" | "disassembled" | "incomplete";
export type ThemePref = "system" | "light" | "dark";
export type Lang = "en" | "de";

export const BUILD_STATUSES: BuildStatus[] = ["not_started", "building", "completed", "partial", "disassembled", "incomplete"];
export const OWNERSHIPS: Ownership[] = ["not_owned", "owned", "wishlist"];

export type UiMode = "full" | "simple";

/** One booklet tile in the simple (child-friendly) interface. */
export interface SimpleBooklet {
  manual_id: number;
  set_id: number;
  set_number: string;
  set_name: string;
  brand: string;
  image: string | null;
  booklet_number: number;
  booklet_count: number;
  page: number | null;
  page_count: number | null;
  last_activity: string | null;
}

export interface LoginProfile {
  username: string;
  display_name: string;
  ui_mode: UiMode;
  avatar: string | null;
}

export interface User {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  can_import: boolean;
  can_upload: boolean;
  can_edit_catalog: boolean;
  language: Lang | null;
  theme: ThemePref;
  ui_mode: UiMode;
  has_password: boolean;
  avatar: string | null;
  must_change_password: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Me extends User {
  permissions: { import: boolean; upload: boolean; edit_catalog: boolean; admin: boolean };
}

export interface SetSummary {
  id: number;
  set_number: string;
  name: string;
  brand: string;
  auto_number?: boolean;
  theme: string;
  subtheme: string;
  year: number | null;
  pieces: number | null;
  age_label: string;
  age_min: number | null;
  image: string | null;
  manual_count: number;
  ownership: Ownership;
  build_status: BuildStatus;
  wishlist_priority: number | null;
  created_at: string | null;
}

export interface Progress {
  page: number;
  zoom: number;
  zoom_mode: "width" | "page" | "custom";
  updated_at?: string;
}

export interface Manual {
  id: number;
  set_id: number;
  name: string;
  booklet_number: number;
  language: string;
  description: string;
  file_size: number;
  sha256: string;
  page_count: number | null;
  source_url: string | null;
  original_filename: string;
  created_at: string;
  cover: string;
  has_custom_cover: boolean;
  progress?: Progress | null;
}

export interface Collection {
  ownership: Ownership;
  quantity: number;
  purchase_date: string | null;
  purchase_price: number | null;
  currency: string;
  location: string;
  notes: string;
  wishlist_priority: number;
  wishlist_notes: string;
  target_price: number | null;
  wishlisted_at: string | null;
}

export interface Build {
  status: BuildStatus;
  notes: string;
  missing_pieces: string;
  started_on: string | null;
  completed_on: string | null;
  updated_at: string | null;
}

export interface SetDetail extends SetSummary {
  description: string;
  keywords: string;
  image_url: string | null;
  instructions_url: string | null;
  source: string;
  updated_at: string | null;
  manuals: Manual[];
  categories: Category[];
  product_url: string | null;
  collection: Collection;
  build: Build;
}

export interface Category {
  name: string;
  slug: string;
}

export interface CategoryFacet extends Category {
  count: number;
  image?: string | null;
}

export interface Paged<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface ThemeFacet {
  name: string;
  count: number;
  subthemes: { name: string; count: number }[];
  image?: string | null;
}

export interface Facets {
  themes: ThemeFacet[];
  categories: CategoryFacet[];
  brands: { name: string; count: number }[];
  year_range: [number | null, number | null];
  pieces_range: [number | null, number | null];
  age_range: [number | null, number | null];
}

export interface ContinueItem {
  set_id: number;
  set_number: string;
  set_name: string;
  image: string | null;
  manual_id: number;
  manual_name: string;
  page: number;
  page_count: number | null;
  build_status: BuildStatus;
  updated_at: string;
}

export interface Dashboard {
  stats: {
    total_sets: number;
    total_manuals: number;
    sets_with_manuals: number;
    owned_sets: number;
    owned_pieces: number;
    completed_builds: number;
    active_builds: number;
    wishlist: number;
  };
  continue_building: ContinueItem[];
  recently_viewed: (SetSummary & { viewed_at: string })[];
  recently_added: SetSummary[];
}

export interface BuildSessionT {
  id: number;
  set_id: number;
  state: "running" | "paused" | "finished";
  started_at: string;
  paused_at: string | null;
  ended_at: string | null;
  paused_seconds: number;
  duration_seconds: number;
  notes: string;
}

export interface SessionsInfo {
  sessions: BuildSessionT[];
  count: number;
  total_seconds: number;
  active: BuildSessionT | null;
}

export interface BuildListItem extends SetSummary {
  build: Build;
  resume: { manual_id: number; manual_name: string; page: number; page_count: number | null } | null;
  sessions: { count: number; total_seconds: number; active: BuildSessionT | null };
}

export interface WishlistItem extends SetSummary {
  collection: Collection;
}

export interface Booklet {
  url: string;
  name: string;
  booklet_number: number;
  language: string;
  description: string;
  cover_url: string | null;
  size_bytes: number | null;
  additional: boolean;
  in_library?: boolean;
}

export interface DiscoverSet {
  set_number: string;
  name: string;
  theme: string;
  subtheme: string;
  year: number | null;
  pieces: number | null;
  age_label: string;
  age_min: number | null;
  description: string;
  image_url: string | null;
  instructions_url: string | null;
  provider: string;
  booklets: Booklet[];
  categories?: Category[];
  product_url?: string | null;
  details_loaded: boolean;
  local_set_id: number | null;
}

export interface ImportItemT {
  id: number;
  kind: "manual" | "image";
  url: string;
  name: string;
  booklet_number: number;
  status: "queued" | "downloading" | "done" | "duplicate" | "failed" | "cancelled";
  bytes_done: number;
  bytes_total: number | null;
  attempts: number;
  error: string;
  manual_id: number | null;
}

export interface ImportJobT {
  id: number;
  resolve: boolean;
  set_id: number | null;
  set_number: string;
  provider: string;
  status: "queued" | "running" | "completed" | "failed" | "partial" | "cancelled";
  created_at: string;
  finished_at: string | null;
  error: string;
  items: ImportItemT[];
}

export interface BackupInfo {
  name: string;
  size: number;
  created_at: string;
  kind: string;
  counts: Record<string, number>;
}

export interface BackupState {
  running: boolean;
  action: string;
  started_at: string | null;
  error: string;
  last_name: string | null;
}

export interface BackupSchedule {
  enabled: boolean;
  interval_hours: number;
  keep: number;
  last_run: string | null;
}
