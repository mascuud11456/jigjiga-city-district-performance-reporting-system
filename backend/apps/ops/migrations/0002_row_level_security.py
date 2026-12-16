"""
PostgreSQL Row-Level Security, immutability triggers and append-only audit.

Role context comes from set_config('app.role' | 'app.district_id') per
request (apps.common.middleware.DBSecurityContextMiddleware). FORCE ROW
LEVEL SECURITY makes the policies apply to the table owner too; the app role
is NOSUPERUSER NOBYPASSRLS, so no application code path can skip them.
"""
from django.db import migrations

FUNCTIONS = r"""
CREATE OR REPLACE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT coalesce(nullif(current_setting('app.role', true), ''), 'none') $$;

CREATE OR REPLACE FUNCTION app_district() RETURNS bigint LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.district_id', true), '')::bigint $$;

-- Readers of submitted data: Mayor, Deputy Mayor, System Administrator (+ jobs).
CREATE OR REPLACE FUNCTION app_is_reader() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT app_role() IN ('mayor', 'deputy_mayor', 'admin', 'system') $$;

CREATE OR REPLACE FUNCTION app_is_own_district(d bigint) RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT app_role() = 'officer' AND d IS NOT NULL AND d = app_district() $$;
"""

DISTRICT_DATA_TABLES = ["submissions_submission", "submission_value", "submissions_attachment"]
LEADERSHIP_TABLES = ["analytics_aggregate", "analytics_evaluation", "reports_report", "reports_reportfile",
                     "submissions_deletionrequest"]


def district_data_policies(t):
    return f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY {t}_select ON {t} FOR SELECT USING (app_is_reader() OR app_is_own_district(district_id));
CREATE POLICY {t}_insert ON {t} FOR INSERT WITH CHECK (app_role() = 'system' OR app_is_own_district(district_id));
CREATE POLICY {t}_update ON {t} FOR UPDATE USING (app_role() = 'system') WITH CHECK (app_role() = 'system');
CREATE POLICY {t}_delete ON {t} FOR DELETE USING (app_role() = 'system');
"""


def leadership_policies(t):
    return f"""
ALTER TABLE {t} ENABLE ROW LEVEL SECURITY;
ALTER TABLE {t} FORCE ROW LEVEL SECURITY;
CREATE POLICY {t}_read ON {t} FOR SELECT USING (app_is_reader());
CREATE POLICY {t}_write ON {t} FOR INSERT WITH CHECK (app_is_reader());
CREATE POLICY {t}_update ON {t} FOR UPDATE USING (app_is_reader()) WITH CHECK (app_is_reader());
CREATE POLICY {t}_delete ON {t} FOR DELETE USING (app_role() = 'system');
"""


CORRECTIONS = """
ALTER TABLE submissions_correctionrequest ENABLE ROW LEVEL SECURITY;
ALTER TABLE submissions_correctionrequest FORCE ROW LEVEL SECURITY;
CREATE POLICY corr_select ON submissions_correctionrequest FOR SELECT
    USING (app_is_reader() OR app_is_own_district(district_id));
CREATE POLICY corr_insert ON submissions_correctionrequest FOR INSERT
    WITH CHECK (app_is_own_district(district_id) OR app_role() = 'system');
-- Officers may only turn a REOPENED request of their own district into PENDING_APPROVAL.
CREATE POLICY corr_update ON submissions_correctionrequest FOR UPDATE
    USING (app_is_reader() OR (app_is_own_district(district_id) AND status = 'REOPENED'))
    WITH CHECK (app_is_reader() OR (app_is_own_district(district_id) AND status = 'PENDING_APPROVAL'));
"""

AUDIT = """
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log FORCE ROW LEVEL SECURITY;
CREATE POLICY audit_insert ON audit_log FOR INSERT WITH CHECK (true);
CREATE POLICY audit_select ON audit_log FOR SELECT USING (app_is_reader());

CREATE OR REPLACE FUNCTION audit_log_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only' USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_append_only();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_append_only();
"""

IMMUTABILITY = """
-- A locked submission's content never changes. The only permitted update is the
-- system marking it superseded when the Mayor approves a correction.
CREATE OR REPLACE FUNCTION submission_lock_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.district_id, NEW.form_type, NEW.report_date, NEW.slot_key, NEW.version, NEW.submitted_by_id,
        NEW.submitted_at, NEW.deadline_at, NEW.is_late, NEW.receipt_no, NEW.content_hash, NEW.comments,
        NEW.challenges, NEW.previous_id, NEW.required_expected, NEW.required_filled)
       IS DISTINCT FROM
       (OLD.district_id, OLD.form_type, OLD.report_date, OLD.slot_key, OLD.version, OLD.submitted_by_id,
        OLD.submitted_at, OLD.deadline_at, OLD.is_late, OLD.receipt_no, OLD.content_hash, OLD.comments,
        OLD.challenges, OLD.previous_id, OLD.required_expected, OLD.required_filled) THEN
        RAISE EXCEPTION 'submission % is locked; use the correction workflow', OLD.receipt_no
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF NOT (OLD.is_current AND NOT NEW.is_current AND NEW.status = 'SUPERSEDED') THEN
        RAISE EXCEPTION 'submission % is locked', OLD.receipt_no USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER submission_lock BEFORE UPDATE ON submissions_submission
    FOR EACH ROW EXECUTE FUNCTION submission_lock_guard();

CREATE OR REPLACE FUNCTION submission_value_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'submitted values are immutable' USING ERRCODE = 'insufficient_privilege';
END $$;
CREATE TRIGGER submission_value_no_update BEFORE UPDATE ON submission_value
    FOR EACH ROW EXECUTE FUNCTION submission_value_immutable();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("ops", "0001_initial"),
        ("audit", "0001_initial"),
        ("submissions", "0002_partition_submission_value"),
        ("analytics", "0001_initial"),
        ("reports", "0001_initial"),
    ]
    operations = [
        migrations.RunSQL(
            FUNCTIONS
            + "".join(district_data_policies(t) for t in DISTRICT_DATA_TABLES)
            + "".join(leadership_policies(t) for t in LEADERSHIP_TABLES)
            + CORRECTIONS + AUDIT + IMMUTABILITY,
            reverse_sql=migrations.RunSQL.noop,
        )
    ]
