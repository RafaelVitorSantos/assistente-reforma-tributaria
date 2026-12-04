#!/bin/sh
# Cópia de segurança diária do banco (serviço `backup` do docker-compose).
# Grava /backups/chatrt-AAAAMMDD-HHMM.dump (formato custom do pg_dump) e mantém os últimos
# BACKUP_DIAS dias (padrão 7). Só toca em arquivos chatrt-*.dump dentro de /backups.
# Restaurar: docker compose exec -T postgres pg_restore -U chatrt -d chatrt --clean < backups/<arquivo>
set -u
DIAS="${BACKUP_DIAS:-7}"
while true; do
  arquivo="/backups/chatrt-$(date +%Y%m%d-%H%M).dump"
  if pg_dump -Fc -f "$arquivo.tmp"; then
    mv "$arquivo.tmp" "$arquivo"
    echo "backup ok: $arquivo ($(du -h "$arquivo" | cut -f1))"
  else
    echo "backup FALHOU"
    find /backups -maxdepth 1 -name 'chatrt-*.dump.tmp' -delete
  fi
  find /backups -maxdepth 1 -name 'chatrt-*.dump' -mtime +"$DIAS" -delete
  sleep 86400
done
