export type Card = {
  key: string;
  kind: "yesno" | "select" | "pair" | "text" | "number" | "timer";
  why: string;
  none_label: string;
  placeholder: string;
  max_length: number;
  chip: string;
  tag: string;
  source: string;
  question: string;
  hint: string;
  records: string;
  options: { value: string; label: string }[];
};

export type FeedState = {
  card: Card | null;
  /** Timer cards put off for now: waiting for when the person next does those tasks. */
  timers_waiting: number;
  progress: { answered_today: number; target: number };
  saved?: string;
};

/** How long one run takes and what that rests on: the log, timings from the feed, or what people said. */
export type TimeEvidence = {
  minutes: number | null;
  source: "log" | "timed" | "stated" | null;
  stated: number | null;
  logged: number | null;
  logged_runs: number;
  timed: number | null;
  timed_samples: number;
  timed_people: number;
};

export type Risk = { severity: number; occurrence: number; detection: number; score: number; label: string };

export type OptionKey = "full" | "assist" | "leave";

export type OptionNumbers = {
  key: OptionKey;
  label: string;
  build_cost: number;
  run_cost: number;
  error_cost: number | null;
  hours_freed: number | null;
  payback_months: number | null;
  npv: Record<string, number>;
  risk: Risk;
};

export type TaskAnalysis = {
  id: string;
  name: string;
  role: string | null;
  department: string | null;
  system: string | null;
  frequency: string;
  runs_per_month: number | null;
  minutes_per_run: number | null;
  time: TimeEvidence;
  hours_per_month: number | null;
  hourly_rate: number | null;
  score: number | null;
  rework_rate_record: number | null;
  exception_rate_reported: number | null;
  blast_radius: { tasks: string[]; task_count: number; team_count: number; label: string };
  single_person: boolean;
  outside_system: boolean;
  also_called: string[];
  origin: string | null;
  time_conflicts: string[];
  options: Record<OptionKey, OptionNumbers>;
  recommendation: { option: OptionKey | null; reason: string };
};

export type RoleRollup = {
  role: string;
  people: number;
  hours_total: number;
  hours_freed: number;
  left_over: string[];
  reviewed: string[];
  saving: "none" | "counted" | "not_counted";
};

export type CandidatesData = {
  tasks: TaskAnalysis[];
  roles: RoleRollup[];
  summary: { tasks_total: number; tasks_worth_automating: number; hours_freed: number; roles_unowned: number };
};

export type Check = { name: string; status: string; done: boolean };

export type Spec = {
  purpose: string;
  trigger: string;
  inputs: string[];
  steps: string[];
  human_review: string[];
  failure_handling: string[];
  shadow_run_measures: string[];
  open_questions: string[];
  model: string;
  at: string;
  for_option: string | null;
};
/** How a fact stands: who agreed, when it was last said, and whether that is longer ago than the assumptions allow. */
export type FactStanding = {
  status: "record" | "one_side" | "confirmed" | "disputed";
  source: string;
  at: string | null;
  stale?: boolean;
  agree?: number;
  disagree?: number;
};
export type ThingFact = FactStanding & { id: string; name: string; also_called: string[] };
export type RoleFact = FactStanding & { role: string; role_id: string };
export type ApproverFact = RoleFact & {
  has_limit: boolean | null;
  up_to: number | null;
  limit_status: "one_side" | "confirmed" | "disputed" | null;
  above: string | null;
};
export type TaskFacts = {
  needs: ThingFact[];
  produces: ThingFact[];
  sign_off: { decision: string; approvers: ApproverFact[] } | null;
  waits_for: (FactStanding & { decision: string; task: string })[];
  answers_for: RoleFact | null;
  currency: string;
};
export type CandidateData = TaskAnalysis & { checks: Check[]; facts: TaskFacts; spec: Spec | null };

export type ValidationData = {
  handoffs: {
    from_records: number;
    reported: number;
    confirmed: number;
    disputed: number;
    waiting: number;
    disagreement_rate: number | null;
    open: { from: string; to: string; status: string }[];
    done: boolean;
  };
  reconciliation: {
    tasks: {
      task_id: string;
      task: string;
      logged_runs_per_month: number | null;
      people_in_log: number;
      people_answered: number;
      exact: number;
      close: number;
      off: number;
      rework_in_log: number | null;
      people_recalling_a_failure: number | null;
    }[];
    answers: number;
    matching: number;
    match_rate: number | null;
    off: number;
    has_log: boolean;
    done: boolean;
  };
  time: {
    tasks: {
      task_id: string;
      task: string;
      source: "log" | "timed";
      measured_minutes: number;
      basis: string;
      stated_minutes: number | null;
      people_answered: number;
      exact: number;
      close: number;
      off: number;
    }[];
    measured: number;
    of: number;
    off: number;
    done: boolean;
  };
  workload: {
    people: { person: string; role: string; logged_tasks: number; unanswered: number; stated_hours: number; share: number; over: boolean }[];
    limit: number;
    over: number;
    done: boolean;
  };
  answers_vs_log_done: boolean;
  walkthroughs: { walker: string; case: string; stuck: string[]; stuck_names: string[]; notes: string; at: string }[];
  walkthrough_done: boolean;
  shadow_runs: {
    task_id: string;
    task: string;
    cases: number;
    differences: number;
    error_rate: number;
    cost_per_error: number | null;
    period: string;
    notes: string;
    at: string;
    enough: boolean;
  }[];
  min_shadow_cases: number;
  signoff: { name: string; at: string } | null;
  tasks: { id: string; name: string }[];
};

export type GuideStep = {
  id: string;
  name: string;
  also_called: string[];
  department: string | null;
  roles: string[];
  system: string | null;
  frequency: string;
  minutes_per_run: number | null;
  comes_from: { task: string; status: string }[];
  goes_to: { task: string; status: string }[];
  ends_here: boolean;
  sign_off_required: boolean | null;
  needs_judgment: boolean | null;
  goes_wrong: string[];
  only_one_person: boolean;
};

export type AiWording = {
  key: string;
  task: string;
  task_id: string;
  kind: string;
  original: string;
  text: string;
  status: "proposed" | "approved" | "rejected" | "failed_check";
  model: string;
};
export type AiPair = { a: string; b: string; a_name: string; b_name: string; reason: string; status: string; state: string };
export type AiData = {
  configured: boolean;
  problem: string | null;
  provider?: string;
  model?: string;
  sent_to?: string;
  tasks: { id: string; name: string }[];
  wording: AiWording[];
  pairs: AiPair[];
};

export type EdgeStatus = "record" | "confirmed" | "one_side" | "disputed";

export type MapTask = {
  id: string;
  name: string;
  role: string | null;
  system: string | null;
  frequency: string;
  outside_system: boolean;
  single_person: boolean;
  top_candidate: boolean;
  follows_previous: boolean;
  added_by_person: boolean;
  also_called: string[];
};

export type ProcessMapData = {
  lanes: { department: string; tasks: MapTask[] }[];
  handoffs: {
    from: string;
    from_department: string | null;
    to: string;
    to_department: string | null;
    status: EdgeStatus;
    how_we_know: string;
    cross_team: boolean;
  }[];
  same_names: { a: string; b: string; a_id: string; b_id: string; merged: boolean; status: string }[];
  same_things: { a: string; b: string; a_id: string; b_id: string; merged: boolean; status: string }[];
  stats: {
    tasks_mapped: number;
    cross_team_handoffs: number;
    cross_team_settled: number;
    disputed: number;
    people_answering: number;
    people_total: number;
  };
};

export type Me = {
  kind: "person" | "admin" | null;
  name?: string;
  /** Administrators only: true for whoever signed in with the main token. */
  owner?: boolean;
  role?: string;
  notice_required?: boolean;
  process: { name: string; sample: boolean };
};

export type AdminPerson = {
  id: string;
  name: string;
  role: string;
  department: string | null;
  answers: number;
  last_answer: string | null;
  link_created: string | null;
  read_notice: boolean;
};
export type PeopleData = { people: AdminPerson[]; notice: string; notice_is_placeholder: boolean };

export type OptionAssumptions = { share_freed: number; build_cost: number; run_cost: number };
export type Assumptions = {
  options: { full: OptionAssumptions; assist: OptionAssumptions };
  annual_discount_rate: number;
  score_leave_below: number;
  score_full_from: number;
  risk_full_below: number;
  daily_target: number;
  working_hours_per_month: number;
  stale_after_days: number;
  currency: string;
};
export type AssumptionsData = {
  assumptions: Assumptions;
  defaults: Assumptions;
  roles: { id: string; name: string; people: number; hourly_rate: number | null }[];
  signoff: { name: string; at: string } | null;
};

export type Administrator = { id: number; name: string; active: boolean; created: string };
export type AuditRow = { at: string; actor: string; action: string; detail: Record<string, unknown> };
export type Forgotten = { answers_deleted: number; places_in_the_map_changed: number };

export type ImportKind = "org_chart" | "event_log" | "sop_tasks" | "loaded_cost";
export type ImportFields = Record<ImportKind, { field: string; required: boolean }[]>;
export type ImportResult = { summary: Record<string, number>; warnings: string[] };

/** An error from the API. `errors` holds one line per problem when the API listed several. */
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public errors: string[] = [],
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    if (detail && typeof detail === "object" && Array.isArray(detail.errors)) {
      throw new ApiError(detail.errors.join(" "), response.status, detail.errors);
    }
    throw new ApiError(typeof detail === "string" ? detail : `Request failed (${response.status})`, response.status);
  }
  return response.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  me: () => request<Me>("/api/me"),
  join: (token: string) => request<{ ok: boolean }>("/api/session/join", json("POST", { token })),
  adminSignIn: (token: string) => request<{ ok: boolean }>("/api/session/admin", json("POST", { token })),
  logout: () => request<{ ok: boolean }>("/api/session/logout", json("POST")),
  notice: () => request<{ text: string; acknowledged: boolean }>("/api/notice"),
  ackNotice: () => request<{ ok: boolean }>("/api/notice/ack", json("POST")),

  nextCard: (later: string[] = [], timing: string | null = null) => {
    const query = new URLSearchParams(later.map((key) => ["later", key]));
    if (timing) query.set("timing", timing);
    const text = query.toString();
    return request<FeedState>(`/api/feed/next${text ? `?${text}` : ""}`);
  },
  answer: (cardKey: string, value: boolean | string | number | null, skip = false, later: string[] = []) =>
    request<FeedState>("/api/feed/answer", json("POST", { card_key: cardKey, value, skip, later })),

  processMap: () => request<ProcessMapData>("/api/process-map"),
  candidates: () => request<CandidatesData>("/api/candidates"),
  candidate: (taskId: string) => request<CandidateData>(`/api/candidates/${encodeURIComponent(taskId)}`),

  people: () => request<PeopleData>("/api/admin/people"),
  makeLink: (personId: string) =>
    request<{ token: string }>(`/api/admin/people/${encodeURIComponent(personId)}/link`, json("POST")),
  personDataUrl: (personId: string) => `/api/admin/people/${encodeURIComponent(personId)}/data`,
  forgetPerson: (personId: string) =>
    request<Forgotten>(`/api/admin/people/${encodeURIComponent(personId)}/forget`, json("POST")),
  separateNames: (a: string, b: string) => request<{ ok: boolean }>("/api/admin/same-names/separate", json("POST", { a, b })),
  admins: () => request<{ admins: Administrator[] }>("/api/admin/admins"),
  addAdmin: (name: string) => request<{ token: string }>("/api/admin/admins", json("POST", { name })),
  removeAdmin: (id: number) => request<{ ok: boolean }>(`/api/admin/admins/${id}/revoke`, json("POST")),
  audit: () => request<{ entries: AuditRow[] }>("/api/admin/audit"),
  setNotice: (text: string) => request<{ ok: boolean }>("/api/admin/notice", json("PUT", { text })),
  assumptions: () => request<AssumptionsData>("/api/admin/assumptions"),
  saveAssumptions: (assumptions: Assumptions, rates: Record<string, number | null>) =>
    request<AssumptionsData>("/api/admin/assumptions", json("PUT", { assumptions, rates })),
  signoff: (name: string) => request<AssumptionsData>("/api/admin/assumptions/signoff", json("POST", { name })),
  importFields: () => request<ImportFields>("/api/admin/import/fields"),
  importRecords: (form: FormData) => request<ImportResult>("/api/admin/import", { method: "POST", body: form }),
  loadSample: () => request<ImportResult>("/api/admin/load-sample", json("POST")),

  validation: () => request<ValidationData>("/api/validation"),
  recordWalkthrough: (body: { walker: string; case: string; stuck: string[]; notes: string }) =>
    request<unknown>("/api/admin/walkthroughs", json("POST", body)),
  recordShadowRun: (
    taskId: string,
    body: { cases: number; differences: number; cost_per_error: number | null; period: string; notes: string },
  ) => request<unknown>(`/api/admin/shadow-runs/${encodeURIComponent(taskId)}`, json("POST", body)),
  guide: () => request<{ steps: GuideStep[] }>("/api/guide"),

  ai: () => request<AiData>("/api/admin/ai"),
  proposeWording: (taskId: string) =>
    request<{ proposed: number; failed_check: number }>("/api/admin/ai/wording/propose", json("POST", { task_id: taskId })),
  decideWording: (keys: string[], decision: "approved" | "rejected") =>
    request<{ changed: number }>("/api/admin/ai/wording/decide", json("POST", { keys, decision })),
  suggestPairs: () => request<{ added: number }>("/api/admin/ai/pairs/suggest", json("POST")),
  dismissPair: (a: string, b: string) => request<{ dismissed: boolean }>("/api/admin/ai/pairs/dismiss", json("POST", { a, b })),
  draftSpec: (taskId: string) => request<Spec>(`/api/admin/candidates/${encodeURIComponent(taskId)}/spec`, json("POST")),
};
