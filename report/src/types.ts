export type Bundle = {
  version: number;
  meta: {
    head: string;
    repo_path?: string;
    repo_name?: string;
    generated_at: string;
    locale?: string;
  };
  facts: {
    metrics: Record<string, unknown>;
    epochs: Array<{
      id: string;
      title: string | null;
      start: string;
      end: string;
      commit_count: number;
      event_ids: string[];
    }>;
    events: Array<{
      id: string;
      epoch_id: string | null;
      title: string;
      event_type: string;
      primary_sha: string;
      authored_at: string;
      paths: string[];
      importance: number;
      linked_pr_ids?: string[];
      shas?: string[];
      commit_count?: number;
      summary?: string;
      modules?: Array<{ module: string; layer?: string; layer_name?: string }>;
      commits?: Array<{
        sha: string;
        summary: string;
        authored_at?: string;
        author?: string;
      }>;
      date_range?: string[];
    }>;
    decisions: Array<{
      id: string;
      title: string;
      context: string;
      decision: string;
      status: string;
      confidence: number;
      source_type: string;
      evidence: Array<{ kind: string; ref: string; quote: string }>;
      paths: string[];
    }>;
    pull_requests?: Array<{
      id: string;
      platform: string;
      number: number;
      title: string;
      body?: string;
      state: string;
      author?: string;
      url?: string;
      linked_commit_shas?: string[];
      merged_at?: number | null;
    }>;
    issues?: Array<{
      id: string;
      platform: string;
      number: number;
      title: string;
      body?: string;
      state: string;
      labels?: string[];
      author?: string;
      url?: string;
    }>;
    graph: {
      nodes: Array<{ id: string; type: string; label: string }>;
      edges: Array<{ source: string; target: string; rel: string }>;
    };
  };
  narrative: {
    provider: string;
    blocks: Array<{
      slot: string;
      ref_id: string | null;
      text: string;
      model?: string;
    }>;
  };
  animation: {
    kind?: string;
    manifest: string;
    frames: string;
  };
};

export type AnimManifest = {
  animation_version: number;
  kind?: string;
  repo_path?: string;
  t0: number;
  t1: number;
  duration_ms: number;
  keyframe_count?: number;
  events: Array<{
    id: string;
    t: number;
    label: string;
    event_type?: string;
    importance?: number;
    linked_pr_ids?: string[];
  }>;
  pull_requests?: Array<{
    id: string;
    t: number;
    number: number;
    title: string;
    url?: string;
    state?: string;
  }>;
  authors: Array<{ id: string; name: string; color: string }>;
};

export type AnimFrame = {
  i: number;
  t: number;
  sha: string;
  summary?: string;
  author_id?: string;
  authored_at?: string;
  modules?: Array<{
    id: string;
    weight: number;
    delta?: number;
    files?: number;
    adds?: number;
    dels?: number;
  }>;
  /** legacy ring frames */
  ops?: Array<{ op: string; path: string; author_id: string; old_path?: string }>;
};
