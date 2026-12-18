"""Undo submissions 0003: restore the original lock trigger, then drop the report-details columns."""
from django.db import migrations

LOCK_SQL = """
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
"""


class Migration(migrations.Migration):
    dependencies = [("submissions", "0003_correctionrequest_proposed_details_and_more")]

    operations = [
        migrations.RunSQL(LOCK_SQL, reverse_sql=migrations.RunSQL.noop),
        migrations.RemoveField(model_name="submission", name="details"),
        migrations.RemoveField(model_name="correctionrequest", name="proposed_details"),
    ]
