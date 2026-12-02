export type PersonInfo = { id: string; name: string; role: string; department: string };

export type Card = {
  key: string;
  kind: "yesno" | "select";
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
  progress: { answered_today: number; target: number };
  saved?: string;
};

export type Risk = { severity: number; occurrence: number; detection: number; score: number; label: string };

export type OptionKey = "full" | "assist" | "leave";

export type OptionNumbers = {
  key: OptionKey;
  label: string;
  build_cost: number;
  run_cost: number;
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
  hours_per_month: number | null;
  hourly_rate: number | null;
  score: number | null;
  rework_rate_record: number | null;
  exception_rate_reported: number | null;
  blast_radius: { tasks: string[]; task_count: number; team_count: number; label: string };
  single_person: boolean;
  outside_system: boolean;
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
export type CandidateData = TaskAnalysis & { checks: Check[] };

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
  stats: {
    tasks_mapped: number;
    cross_team_handoffs: number;
    cross_team_settled: number;
    disputed: number;
    people_answering: number;
    people_total: number;
  };
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(detail?.detail ?? `Request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  people: () => request<PersonInfo[]>("/api/people"),
  nextCard: (personId: string) => request<FeedState>(`/api/feed/next?person_id=${encodeURIComponent(personId)}`),
  answer: (personId: string, cardKey: string, value: boolean | string | null, skip = false) =>
    request<FeedState>("/api/feed/answer", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ person_id: personId, card_key: cardKey, value, skip }),
    }),
  processMap: () => request<ProcessMapData>("/api/process-map"),
  candidates: () => request<CandidatesData>("/api/candidates"),
  candidate: (taskId: string) => request<CandidateData>(`/api/candidates/${encodeURIComponent(taskId)}`),
};
