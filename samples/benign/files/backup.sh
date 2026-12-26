#!/bin/sh
# Nightly backup of the shared folders to the backup server.
# Runs from cron at 02:30 as the backup user.
set -eu

SRC="/srv/share"
DEST="backup@backup01.corp.example.com:/backups/fileserver01"
STAMP=$(date +%Y-%m-%d)
LOG="/var/log/backup/backup-$STAMP.log"

mkdir -p /var/log/backup
echo "backup started $(date -Is)" >> "$LOG"
tar -czf "/var/tmp/share-$STAMP.tar.gz" -C "$SRC" Finance HR Projects
rsync -a --delete --exclude '*.tmp' "$SRC/" "$DEST/current/" >> "$LOG" 2>&1
rsync -a "/var/tmp/share-$STAMP.tar.gz" "$DEST/archive/" >> "$LOG" 2>&1
find /var/tmp -name 'share-*.tar.gz' -mtime +7 -delete
echo "backup finished $(date -Is)" >> "$LOG"
