export type Bundle = {
  version: number;
  meta: {
    head: string;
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
    manifest: string;
    frames: string;
  };
};

export type AnimManifest = {
  animation_version: number;
  t0: number;
  t1: number;
  duration_ms: number;
  keyframe_count?: number;
  events: Array<{ id: string; t: number; label: string; path_prefix: string }>;
  authors: Array<{ id: string; name: string; color: string }>;
};

export type AnimFrame = {
  i: number;
  t: number;
  sha: string;
  ops: Array<{ op: string; path: string; author_id: string; old_path?: string }>;
};
