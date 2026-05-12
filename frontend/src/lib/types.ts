export interface SlideElement {
  id: string;
  shape_id: number;
  name: string;
  kind:
    | "text"
    | "image"
    | "table"
    | "chart"
    | "shape"
    | "group"
    | "media"
    | "placeholder"
    | "unknown";
  text: string;
  x: number;
  y: number;
  width: number;
  height: number;
  editable_fields: string[];
  metadata: Record<string, unknown>;
}

export interface SlideModel {
  id: string;
  index: number;
  title: string | null;
  elements: SlideElement[];
}

export interface PresentationDocument {
  id: string;
  source_filename: string;
  version: number;
  created_at: string;
  updated_at: string;
  slides: SlideModel[];
}

export interface BrandbookProfile {
  primary_colors: string[];
  accent_colors: string[];
  background_colors: string[];
  font_families: string[];
  headline_font: string | null;
  body_font: string | null;
  tone_keywords: string[];
  layout_principles: string[];
  chart_style_hints: string[];
  icon_style_hints: string[];
  imagery_style_hints: string[];
  do_rules: string[];
  dont_rules: string[];
  confidence: number;
  source: "heuristic" | "llm" | "vlm" | "llm+vlm";
}

export interface UploadPresentationResponse {
  presentation: PresentationDocument;
}

export interface PresentationSummary {
  id: string;
  source_filename: string;
  version: number;
  updated_at: string;
  slides_count: number;
}

export interface ListPresentationsResponse {
  presentations: PresentationSummary[];
}

export interface AuthUser {
  id?: string | null;
  username: string;
  display_name: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthUser;
}

export type PresentationCommand =
  | {
      type: "set_text";
      slide_id: string;
      element_id: string;
      text: string;
    }
  | {
      type: "move_element";
      slide_id: string;
      element_id: string;
      x: number;
      y: number;
    }
  | {
      type: "resize_element";
      slide_id: string;
      element_id: string;
      width: number;
      height: number;
    }
  | {
      type: "set_geometry";
      slide_id: string;
      element_id: string;
      x: number;
      y: number;
      width: number;
      height: number;
    }
  | {
      type: "add_text_element";
      slide_id: string;
      text: string;
      x: number;
      y: number;
      width: number;
      height: number;
      name?: string;
    }
  | {
      type: "add_slide";
      title?: string | null;
    }
  | {
      type: "delete_element";
      slide_id: string;
      element_id: string;
    }
  | {
      type: "set_table_cell_text";
      slide_id: string;
      element_id: string;
      row: number;
      col: number;
      text: string;
    }
  | {
      type: "set_chart_title";
      slide_id: string;
      element_id: string;
      title: string;
    }
  | {
      type: "set_shape_style";
      slide_id: string;
      element_id: string;
      fill_color_hex?: string | null;
      line_color_hex?: string | null;
      line_width_pt?: number | null;
    }
  | {
      type: "set_text_style";
      slide_id: string;
      element_id: string;
      font_name?: string | null;
      font_size_pt?: number | null;
      bold?: boolean | null;
      italic?: boolean | null;
      color_hex?: string | null;
    };
export interface TemplateDocument {
  id: string;
  name: string;
  source_filename: string;
  created_at: string;
  updated_at: string;
  slides: SlideModel[];
  brandbook: BrandbookProfile | null;
}

export interface TemplateSummary {
  id: string;
  name: string;
  source_filename: string;
  updated_at: string;
  slides_count: number;
  has_brandbook: boolean;
}

export interface UploadTemplateResponse {
  template: TemplateDocument;
}

export interface ListTemplatesResponse {
  templates: TemplateSummary[];
}

export interface SlideSemanticContext {
  slide_id: string;
  image_caption?: string | null;
  tags?: string[];
  extra_text?: string | null;
}

export interface MatchSlidesRequest {
  query_text: string;
  top_k?: number;
  include_semantic_text?: boolean;
  slide_ids?: string[];
  contexts?: SlideSemanticContext[];
}

export interface SlideMatchResult {
  rank: number;
  slide_id: string;
  score: number;
  matched_signals: string[];
  semantic_text: string | null;
}

export interface MatchSlidesResponse {
  model_name: string;
  vector_space: "shared_text_embedding_space";
  source_kind: "presentation" | "template";
  source_id: string;
  total_slides: number;
  query_text: string;
  results: SlideMatchResult[];
}

export interface ExtractTemplateBrandbookResponse {
  template_id: string;
  template_name: string;
  brandbook: BrandbookProfile;
  observations: string[];
}

export interface PresentationPromptEditRequest {
  prompt: string;
  apply_commands?: boolean;
}

export interface PresentationPromptEditResponse {
  presentation: PresentationDocument | null;
  commands: PresentationCommand[];
  brandbook: BrandbookProfile | null;
  resolved_target_slide_ids: string[];
  context_by_target_slide: Record<string, string[]>;
  resolution_trace: string[];
  agent_trace: string[];
}
