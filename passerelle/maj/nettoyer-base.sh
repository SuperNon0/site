#!/usr/bin/env bash
# Ménage de la base d'Authentik : elle avait grossi jusqu'à 3,8 Go et rempli le disque (erreur 502, 21/12/2026).
# Efface ce qu'Authentik garde pour rien : les tâches finies de plus de 3 jours et les événements de plus de
# 30 jours. Rien d'autre : ni compte, ni réglage, ni site. Une sauvegarde de la base est faite avant.
#
# Usage (dans le LXC, dossier passerelle/) :
#   sudo ./maj/nettoyer-base.sh          ménage + la base rend la place au disque (Authentik ralentit 1 à 5 min)
#   sudo ./maj/nettoyer-base.sh --leger  ménage seul, sans bloquer (lancé chaque semaine par le service
#                                        passerelle-menage, voir maj/installer-service.sh)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # dossier passerelle/
LEGER=0; [ "${1:-}" = "--leger" ] && LEGER=1

psql() { docker compose exec -T postgresql psql -U authentik -d authentik -v ON_ERROR_STOP=1 -q "$@"; }

taille() {
  psql -t -A -c "SELECT pg_size_pretty(pg_database_size('authentik'))"
}

echo "→ Taille de la base avant : $(taille)"
if [ "$LEGER" = 0 ]; then
  echo "→ Les tables les plus grosses :"
  psql -c "SELECT relname AS \"table\", pg_size_pretty(pg_total_relation_size(relid)) AS taille
           FROM pg_catalog.pg_statio_user_tables ORDER BY pg_total_relation_size(relid) DESC LIMIT 6"
  echo "→ Sauvegarde de la base (data/sauvegardes/)"
  mkdir -p data/sauvegardes
  docker compose exec -T postgresql pg_dump -U authentik authentik | gzip -1 > "data/sauvegardes/authentik-$(date +%F-%H%M)-avant-menage.sql.gz"
  ls -1t data/sauvegardes/*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f
fi

echo "→ Ménage (tâches finies de plus de 3 jours, événements de plus de 30 jours)"
# Par paquets de 50 000 lignes, sans toucher aux tâches en cours. Une table absente est sautée.
psql <<'SQL'
DO $$
DECLARE
  n bigint; total bigint := 0;
BEGIN
  CREATE TEMP TABLE vieilles (id uuid PRIMARY KEY);
  CREATE TEMP TABLE vieux (id uuid PRIMARY KEY);
  IF to_regclass('authentik_tasks_task') IS NOT NULL THEN
    LOOP
      INSERT INTO vieilles SELECT message_id FROM authentik_tasks_task
        WHERE state IN ('done', 'rejected') AND mtime < now() - interval '3 days' LIMIT 50000;
      GET DIAGNOSTICS n = ROW_COUNT;
      EXIT WHEN n = 0;
      IF to_regclass('authentik_tasks_taskdependency') IS NOT NULL THEN
        DELETE FROM authentik_tasks_taskdependency
          WHERE task_id IN (SELECT id FROM vieilles) OR dependency_id IN (SELECT id FROM vieilles);
      END IF;
      IF to_regclass('authentik_tasks_tasklog') IS NOT NULL THEN
        DELETE FROM authentik_tasks_tasklog WHERE task_id IN (SELECT id FROM vieilles);
      END IF;
      DELETE FROM authentik_tasks_task WHERE message_id IN (SELECT id FROM vieilles);
      TRUNCATE vieilles;
      total := total + n;
    END LOOP;
    RAISE NOTICE '  % tâches finies effacées', total;
  END IF;

  total := 0;
  IF to_regclass('authentik_events_event') IS NOT NULL THEN
    LOOP
      TRUNCATE vieux;
      INSERT INTO vieux SELECT event_uuid FROM authentik_events_event
        WHERE created < now() - interval '30 days' LIMIT 50000;
      GET DIAGNOSTICS n = ROW_COUNT;
      EXIT WHEN n = 0;
      IF to_regclass('authentik_events_notification') IS NOT NULL THEN
        UPDATE authentik_events_notification SET event_id = NULL WHERE event_id IN (SELECT id FROM vieux);
      END IF;
      DELETE FROM authentik_events_event WHERE event_uuid IN (SELECT id FROM vieux);
      total := total + n;
    END LOOP;
    RAISE NOTICE '  % vieux événements effacés', total;
  END IF;
END $$;
SQL

TABLES=""
for t in authentik_tasks_task authentik_tasks_tasklog authentik_tasks_taskdependency authentik_events_event authentik_events_notification; do
  [ "$(psql -t -A -c "SELECT to_regclass('$t') IS NOT NULL")" = "t" ] && TABLES="$TABLES $t"
done
if [ -n "$TABLES" ]; then
  if [ "$LEGER" = 1 ]; then
    echo "→ La base réutilise la place libérée (VACUUM)"
    for t in $TABLES; do psql -c "VACUUM (ANALYZE) $t"; done
  else
    echo "→ La base rend la place au disque (VACUUM FULL : Authentik peut ralentir quelques minutes)"
    for t in $TABLES; do psql -c "VACUUM (FULL, ANALYZE) $t"; done
  fi
fi
echo "→ Taille de la base après : $(taille)"
echo "✓ Ménage fini"
