FROM postgres:18
# pg_basebackup/pg_combinebackup/pg_dump come with the image; add GnuPG (AES-256), cron,
# rsync (file storage copy) and rclone (off-site copy to any S3-compatible bucket).
RUN apt-get update \
    && apt-get install -y --no-install-recommends gnupg cron curl ca-certificates rsync rclone \
    && apt-get clean
COPY backup.sh restore.sh verify-restore.sh /usr/local/bin/
COPY crontab /etc/cron.d/jca-backup
COPY entrypoint.sh /entrypoint.sh
RUN chmod 0644 /etc/cron.d/jca-backup && chmod +x /entrypoint.sh /usr/local/bin/backup.sh \
        /usr/local/bin/restore.sh /usr/local/bin/verify-restore.sh
ENTRYPOINT ["/entrypoint.sh"]
