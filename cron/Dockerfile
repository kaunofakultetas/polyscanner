# ------------------------------------------------------------
#  [*] Cron — scheduled jobs
#
#  Tiny scheduler container: busybox crond + docker CLI.
#  Runs `docker exec` into polyscanner-django on schedule
#  (see ./crontab — GENERATED from django/ops/jobs.py by
#  `manage.py print_crontab`, never edited by hand). Every
#  run records itself in the database (ops JobRun), which is
#  what the GUI's system panel shows. Needs
#  /var/run/docker.sock mounted.
#
#  The crontab is baked in at build time so it is owned by
#  root — busybox crond silently ignores crontab files with
#  other owners.
# ------------------------------------------------------------

FROM docker:29-cli

COPY crontab /etc/crontabs/root
RUN chmod 600 /etc/crontabs/root

CMD ["crond", "-f", "-d", "8"]
