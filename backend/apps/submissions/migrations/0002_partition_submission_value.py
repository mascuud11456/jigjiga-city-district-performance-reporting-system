"""
Re-create submission_value as a table partitioned by RANGE(report_date), one
partition per Gregorian year. New yearly partitions are created ahead of time
by apps.ops.tasks.ensure_partitions; partitions older than the raw-data
retention window are exported to compressed archive and detached.
"""
from django.db import migrations

YEARS = range(2024, 2029)

CREATE = """
DROP TABLE submission_value;
CREATE SEQUENCE submission_value_id_seq AS bigint;
CREATE TABLE submission_value (
    id bigint NOT NULL DEFAULT nextval('submission_value_id_seq'),
    submission_id bigint NOT NULL REFERENCES submissions_submission(id) DEFERRABLE INITIALLY DEFERRED,
    indicator_id bigint NOT NULL REFERENCES catalog_indicator(id) DEFERRABLE INITIALLY DEFERRED,
    district_id bigint NOT NULL REFERENCES catalog_district(id) DEFERRABLE INITIALLY DEFERRED,
    report_date date NOT NULL,
    value numeric(18,4) NULL,
    is_outlier boolean NOT NULL DEFAULT false,
    PRIMARY KEY (id, report_date),
    UNIQUE (submission_id, indicator_id, report_date)
) PARTITION BY RANGE (report_date);
ALTER SEQUENCE submission_value_id_seq OWNED BY submission_value.id;
CREATE INDEX submission_value_district_date ON submission_value (district_id, report_date);
CREATE INDEX submission_value_indicator_date ON submission_value (indicator_id, report_date);
CREATE TABLE submission_value_default PARTITION OF submission_value DEFAULT;
""" + "".join(
    f"CREATE TABLE submission_value_y{y} PARTITION OF submission_value "
    f"FOR VALUES FROM ('{y}-01-01') TO ('{y + 1}-01-01');\n" for y in YEARS
)


class Migration(migrations.Migration):
    dependencies = [("submissions", "0001_initial")]
    operations = [migrations.RunSQL(CREATE, reverse_sql=migrations.RunSQL.noop)]
