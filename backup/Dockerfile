FROM postgres:17-bookworm

ENV TZ=Europe/Paris
RUN apt-get update \
    && apt-get install -y --no-install-recommends cron tzdata util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/share/zoneinfo/Europe/Paris /etc/localtime \
    && echo Europe/Paris > /etc/timezone

COPY --chmod=0755 backup/start.sh /usr/local/bin/start_backup
COPY --chmod=0755 backup/dump.sh /usr/local/bin/backup_olap
COPY --chmod=0644 backup/novashop.cron /etc/cron.d/novashop-backup
ENTRYPOINT ["/usr/local/bin/start_backup"]
