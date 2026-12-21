-- Migration 018: count every change that can move a player's stats, so cached stats know when they are stale.
BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TABLE IF NOT EXISTS users.stats_versions (
    user_id UUID PRIMARY KEY REFERENCES users.users(id) ON DELETE CASCADE,
    version BIGINT NOT NULL DEFAULT 1
);

CREATE OR REPLACE FUNCTION users.bump_stats_versions(user_ids UUID[])
RETURNS VOID AS $$
    INSERT INTO users.stats_versions AS v (user_id)
    SELECT u.id FROM users.users u WHERE u.id = ANY(user_ids) ORDER BY u.id
    ON CONFLICT (user_id) DO UPDATE SET version = v.version + 1;
$$ LANGUAGE sql;

CREATE OR REPLACE FUNCTION users.bump_players_of_courses(course_ids UUID[])
RETURNS VOID AS $$
    SELECT users.bump_stats_versions(ARRAY(
        SELECT DISTINCT r.user_id FROM users.rounds r WHERE r.course_id = ANY(course_ids)
    ));
$$ LANGUAGE sql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_owner() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_stats_versions(ARRAY[OLD.user_id, NEW.user_id]);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_user() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_stats_versions(ARRAY[NEW.id]);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_hole_score() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_stats_versions(ARRAY(
        SELECT r.user_id FROM users.rounds r WHERE r.id IN (OLD.round_id, NEW.round_id)
    ));
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_course() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_players_of_courses(ARRAY[OLD.id, NEW.id]);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_course_part() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_players_of_courses(ARRAY[OLD.course_id, NEW.course_id]);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_tee_part() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_players_of_courses(ARRAY(
        SELECT t.course_id FROM courses.tees t WHERE t.id IN (OLD.tee_id, NEW.tee_id)
    ));
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION users.stats_changed_by_user_tee_part() RETURNS TRIGGER AS $$
BEGIN
    PERFORM users.bump_stats_versions(ARRAY(
        SELECT ut.user_id FROM users.user_tees ut WHERE ut.id IN (OLD.tee_id, NEW.tee_id)
    ));
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_rounds_stats ON users.rounds;
CREATE TRIGGER trg_rounds_stats
    AFTER INSERT OR UPDATE OR DELETE ON users.rounds
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_owner();

DROP TRIGGER IF EXISTS trg_hole_scores_stats ON users.hole_scores;
CREATE TRIGGER trg_hole_scores_stats
    AFTER INSERT OR UPDATE OR DELETE ON users.hole_scores
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_hole_score();

DROP TRIGGER IF EXISTS trg_users_stats ON users.users;
CREATE TRIGGER trg_users_stats
    AFTER UPDATE ON users.users
    FOR EACH ROW
    WHEN ((OLD.handicap_index, OLD.last_handicap_update, OLD.home_course_id, OLD.scoring_goal, OLD.scoring_goal_nine)
        IS DISTINCT FROM (NEW.handicap_index, NEW.last_handicap_update, NEW.home_course_id, NEW.scoring_goal, NEW.scoring_goal_nine))
    EXECUTE FUNCTION users.stats_changed_by_user();

DROP TRIGGER IF EXISTS trg_courses_stats ON courses.courses;
CREATE TRIGGER trg_courses_stats
    AFTER UPDATE OR DELETE ON courses.courses
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_course();

DROP TRIGGER IF EXISTS trg_holes_stats ON courses.holes;
CREATE TRIGGER trg_holes_stats
    AFTER INSERT OR UPDATE OR DELETE ON courses.holes
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_course_part();

DROP TRIGGER IF EXISTS trg_tees_stats ON courses.tees;
CREATE TRIGGER trg_tees_stats
    AFTER INSERT OR UPDATE OR DELETE ON courses.tees
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_course_part();

DROP TRIGGER IF EXISTS trg_tee_yardages_stats ON courses.tee_yardages;
CREATE TRIGGER trg_tee_yardages_stats
    AFTER INSERT OR UPDATE OR DELETE ON courses.tee_yardages
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_tee_part();

DROP TRIGGER IF EXISTS trg_tee_ratings_stats ON courses.tee_ratings;
CREATE TRIGGER trg_tee_ratings_stats
    AFTER INSERT OR UPDATE OR DELETE ON courses.tee_ratings
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_tee_part();

DROP TRIGGER IF EXISTS trg_user_tees_stats ON users.user_tees;
CREATE TRIGGER trg_user_tees_stats
    AFTER INSERT OR UPDATE OR DELETE ON users.user_tees
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_owner();

DROP TRIGGER IF EXISTS trg_user_tee_ratings_stats ON users.user_tee_ratings;
CREATE TRIGGER trg_user_tee_ratings_stats
    AFTER INSERT OR UPDATE OR DELETE ON users.user_tee_ratings
    FOR EACH ROW EXECUTE FUNCTION users.stats_changed_by_user_tee_part();

COMMIT;
