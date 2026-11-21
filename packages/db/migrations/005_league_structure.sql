-- =============================================================================
-- 005_league_structure.sql
--
-- Inputs for leagues where every pair meets a set number of times, most games
-- are on weekends, and weeknights are used only when needed (docs/MVP.md:
-- AD1, AD3, AD4, AD5).
--
--   * divisions.meetings_per_opponent: "meet each opponent N times", as an
--     alternative to games_per_team (never both)
--   * divisions.allow_back_to_back_days: weekend leagues play Saturday and
--     Sunday; only divisions that avoid back-to-back days are penalized
--   * slot_rules.is_fallback: a window used only when preferred times run out
--   * time_slots.slot_rule_id: the rule that produced a slot, so slots follow
--     their rule's fallback flag and slot generation can remove stale slots
--
-- HOW TO RUN (pgAdmin): open a Query Tool on the skeddie database and execute
-- the whole file. It runs in one transaction: if any check fails, nothing is
-- applied (run ROLLBACK; if pgAdmin reports the transaction as aborted).
-- =============================================================================

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.schema_migrations WHERE version = '004_row_security') THEN
        RAISE EXCEPTION '005_league_structure needs 004_row_security to be applied first';
    END IF;
    IF EXISTS (SELECT 1 FROM public.schema_migrations WHERE version = '005_league_structure') THEN
        RAISE EXCEPTION '005_league_structure has already been applied to this database';
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- 1. How often teams meet, and rest between games
-- -----------------------------------------------------------------------------

ALTER TABLE public.divisions
    ADD COLUMN meetings_per_opponent integer,
    ADD COLUMN allow_back_to_back_days boolean DEFAULT false NOT NULL,
    ADD CONSTRAINT divisions_meetings_per_opponent_check CHECK (meetings_per_opponent > 0),
    ADD CONSTRAINT divisions_one_game_count_check CHECK (games_per_team IS NULL OR meetings_per_opponent IS NULL);

-- -----------------------------------------------------------------------------
-- 2. Preferred and fallback game times
-- -----------------------------------------------------------------------------

ALTER TABLE public.slot_rules ADD COLUMN is_fallback boolean DEFAULT false NOT NULL;

-- A slot belongs to a rule of its own season (composite FK, like 001's).
ALTER TABLE public.slot_rules ADD CONSTRAINT slot_rules_id_season_key UNIQUE (id, season_id);
ALTER TABLE public.time_slots
    ADD COLUMN slot_rule_id uuid,
    ADD CONSTRAINT time_slots_slot_rule_season_fkey FOREIGN KEY (slot_rule_id, season_id)
        REFERENCES public.slot_rules (id, season_id) ON DELETE SET NULL (slot_rule_id);
CREATE INDEX idx_time_slots_slot_rule ON public.time_slots USING btree (slot_rule_id);

-- -----------------------------------------------------------------------------
-- 3. Documentation
-- -----------------------------------------------------------------------------

COMMENT ON COLUMN public.divisions.meetings_per_opponent IS
    'Each team meets every division opponent this many times (2 = double round robin). Set this or games_per_team, never both.';
COMMENT ON COLUMN public.divisions.games_per_team IS
    'Each team plays this many games (a partial round robin). Set this or meetings_per_opponent, never both.';
COMMENT ON COLUMN public.divisions.allow_back_to_back_days IS
    'true: games on consecutive days are fine (e.g. Saturday and Sunday). false: the scheduler avoids them where it can.';
COMMENT ON COLUMN public.slot_rules.is_fallback IS
    'true: a fallback window (e.g. weeknights), used only when preferred windows run out and spread fairly across teams.';
COMMENT ON COLUMN public.time_slots.slot_rule_id IS
    'The rule that produced this slot; NULL for slots created before 005 until the next slot generation links them.';

INSERT INTO public.schema_migrations (version) VALUES ('005_league_structure');

COMMIT;
