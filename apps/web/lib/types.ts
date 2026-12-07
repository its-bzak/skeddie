// The Skeddie API's response shapes (apps/solver/routers). Dates are ISO
// strings: YYYY-MM-DD for dates, HH:MM:SS for local times of day, and full
// timestamps with an offset for instants.

export type Organization = { id: string; name: string; timezone: string };

export type Me = {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  organizations: Organization[];
};

export type Season = {
  id: string;
  name: string;
  sport: string;
  start_date: string;
  end_date: string;
  makeup_weeks: number;
};

export type Team = { id: string; name: string };

export type Division = {
  id: string;
  name: string;
  teams: Team[];
  meetings_per_opponent: number | null;
  games_per_team: number | null;
  max_games_per_week: number | null;
  allow_back_to_back_days: boolean;
  planned_games_per_team: number | null;
};

export type Field = { id: string; name: string; venue_name: string | null };

export type SlotRule = {
  id: string;
  field_id: string;
  division_id: string | null;
  day_of_week: number; // 0 = Monday
  start_time: string;
  end_time: string;
  game_length_minutes: number;
  is_fallback: boolean;
};

export type DayOff = { id: string; start_date: string; end_date: string | null; reason: string | null };

export type Setup = {
  season: Season;
  divisions: Division[];
  fields: Field[];
  slot_rules: SlotRule[];
  days_off: DayOff[];
  planned_games: number;
  slots: number;
  fallback_slots: number;
  default_time_limit_seconds: number;
};

export type Slot = {
  id: string;
  field_id: string;
  field_name: string;
  start_time: string;
  end_time: string;
  is_fallback: boolean;
  division_id: string | null;
  event_id: string | null;
};

export type GameEvent = {
  id: string;
  status: "Draft" | "Published" | "Cancelled";
  division_id: string;
  division_name: string;
  home_team: Team;
  away_team: Team;
  slot: { id: string; field_id: string; field_name: string; start_time: string; end_time: string } | null;
};

export type Quality = {
  off_pace_games: number;
  same_day_doubles: number;
  back_to_backs: number;
  fallback_games: number;
  most_fallback_games_for_one_team: number;
  proven_optimal: boolean;
};

export type RunStatus = "queued" | "running" | "scheduled" | "precheck_failed" | "infeasible" | "timeout" | "error";

export type ScheduleRun = {
  id: string;
  season_id: string;
  status: RunStatus;
  time_limit_seconds: number;
  games_scheduled: number;
  solver_status: string | null;
  solve_seconds: number | null;
  issues: string[];
  quality: Quality | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type SlotGeneration = {
  created: number;
  already_present: number;
  removed: number;
  blacked_out: number;
  stale_booked: string[];
  skipped: string[];
};
