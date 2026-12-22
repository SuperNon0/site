#!/usr/bin/env bash
# Ménage de la base d'Authentik : elle avait grossi jusqu'à 3,8 Go et rempli le disque (erreur 502, 21/12/2026).
# Efface ce qu'Authentik garde pour rien : les tâches finies de plus de 3 jours et les événements de plus de
# 30 jours. Rien d'autre : ni compte, ni réglage, ni site. Une sauvegarde de la base est faite avant.
#
# Usage (dans le LXC, dossier passerelle/) :
#   sudo ./maj/nettoyer-base.sh          ménage + la base rend la place au disque (Authentik ralentit 1 à 5 min)
#   sudo ./maj/nettoyer-base.sh --leger  ménage seul, sans bloquer (lancé chaque semaine par le service
#                                        passerelle-menage, voir maj/installer-menage.sh)
#   sudo ./maj/nettoyer-base.sh --verifier  ne change rien : taille, place qu'il faut, gain estimé (pour Réparer)
# Sortie : 0 fait ; 3 pas assez de place libre (rien touché) ; 4 un ménage tourne déjà (rien touché).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."   # dossier passerelle/
LEGER=0; [ "${1:-}" = "--leger" ] && LEGER=1
VERIFIER=0; [ "${1:-}" = "--verifier" ] && VERIFIER=1

psql() { docker compose exec -T postgresql psql -U authentik -d authentik -v ON_ERROR_STOP=1 -q "$@"; }

taille() {
  psql -t -A -c "SELECT pg_size_pretty(pg_database_size('authentik'))"
}

libre() { df -PB1 data | awk 'NR == 2 { print $4 }'; }

# « taille plus_grosse gain », en octets, sans rien changer. Le gain est une estimation : la taille des tables
# moins ce que pèsent les lignes gardées (d'après les statistiques de Postgres).
mesurer() {
  psql -t -A -F ' ' <<'SQL'
SET statement_timeout = '60s';
CREATE FUNCTION pg_temp.mesurer() RETURNS TABLE (taille bigint, plus_grosse bigint, gain bigint) LANGUAGE plpgsql AS $$
-- Grosse table : on compte sur un échantillon d'environ 200 Mo, pas sur tout.
DECLARE t text; ech numeric; total bigint; part numeric; lignes numeric; largeur numeric; g numeric := 0; gros bigint := 0;
BEGIN
  FOREACH t IN ARRAY ARRAY['authentik_tasks_task', 'authentik_tasks_tasklog', 'authentik_tasks_taskdependency',
                           'authentik_events_event', 'authentik_events_notification'] LOOP
    CONTINUE WHEN to_regclass(t) IS NULL;
    total := pg_total_relation_size(to_regclass(t));
    gros := greatest(gros, total);
    CONTINUE WHEN total < 20 * 1024 * 1024;
    SELECT reltuples INTO lignes FROM pg_class WHERE oid = to_regclass(t);
    SELECT sum(avg_width) INTO largeur FROM pg_stats WHERE tablename = t;
    CONTINUE WHEN lignes < 0 OR largeur IS NULL;      -- jamais analysée : on n'invente pas de gain
    part := 1;
    IF t LIKE 'authentik_tasks_%' THEN
      ech := least(100, greatest(0.1, 100 * 200e6 / greatest(pg_relation_size('authentik_tasks_task'), 1)));
      EXECUTE format($q$SELECT coalesce(count(*) FILTER (WHERE NOT (state IN ('done', 'rejected')
          AND mtime < now() - interval '3 days'))::numeric / nullif(count(*), 0), 1)
        FROM authentik_tasks_task TABLESAMPLE SYSTEM (%s)$q$, ech) INTO part;
    ELSIF t = 'authentik_events_event' THEN
      ech := least(100, greatest(0.1, 100 * 200e6 / greatest(pg_relation_size(t::regclass), 1)));
      EXECUTE format($q$SELECT coalesce(count(*) FILTER (WHERE created >= now() - interval '30 days')::numeric
          / nullif(count(*), 0), 1) FROM authentik_events_event TABLESAMPLE SYSTEM (%s)$q$, ech) INTO part;
    END IF;
    g := g + greatest(0, total - lignes * part * (largeur + 40) * 1.7);
  END LOOP;
  RETURN QUERY SELECT pg_database_size(current_database()), gros, g::bigint;
END $$;
SELECT * FROM pg_temp.mesurer();
SQL
}

if [ "$VERIFIER" = 1 ] || [ "$LEGER" = 0 ]; then
  MESURE="$(mesurer)"
  read -r TAILLE GROSSE GAIN <<<"$MESURE"
  # Réécrire une table demande sa place une deuxième fois ; il faut aussi celle de la sauvegarde et 1 Go de marge
  # pour les écritures de Postgres. Un disque plein au milieu arrêterait Authentik : on vérifie avant.
  BESOIN=$(( GROSSE + TAILLE / 2 + 1073741824 ))
else
  BESOIN=1073741824
fi
if [ "$VERIFIER" = 1 ]; then
  echo "taille=$TAILLE besoin=$BESOIN libre=$(libre) gain=$GAIN"
  exit 0
fi

# Un seul ménage à la fois (celui du dimanche, celui du bouton Réparer, ou à la main).
exec 8>/run/lock/passerelle-base.lock
flock -n 8 || { echo "✗ Un ménage de la base tourne déjà : rien n'a été touché."; exit 4; }

if [ "$(libre)" -lt "$BESOIN" ]; then
  echo "✗ Pas assez de place libre pour ce ménage : il faut $(( BESOIN / 1048576 )) Mo, il reste $(( $(libre) / 1048576 )) Mo. Rien n'a été touché."
  exit 3
fi

echo "→ Taille de la base avant : $(taille)"
if [ "$LEGER" = 0 ]; then
  echo "→ Les tables les plus grosses :"
  psql -c "SELECT relname AS \"table\", pg_size_pretty(pg_total_relation_size(relid)) AS taille
           FROM pg_catalog.pg_statio_user_tables ORDER BY pg_total_relation_size(relid) DESC LIMIT 6"
  echo "→ Sauvegarde de la base (data/sauvegardes/)"
  mkdir -p data/sauvegardes
  # D'abord sous un autre nom : une sauvegarde coupée en route ne compte pas parmi les bonnes. Si elle rate, on
  # s'arrête ici, avant d'effacer quoi que ce soit.
  S="data/sauvegardes/authentik-$(date +%F-%H%M)-avant-menage.sql.gz"
  trap 'rm -f "$S.partiel"' EXIT
  docker compose exec -T postgresql pg_dump -U authentik authentik | gzip -1 > "$S.partiel"
  gzip -dc "$S.partiel" | tail -n 20 | grep -q "PostgreSQL database dump complete" \
    || { echo "✗ La sauvegarde n'est pas complète : rien n'a été touché."; exit 1; }
  mv "$S.partiel" "$S"
  ls -1t data/sauvegardes/*.sql.gz 2>/dev/null | tail -n +8 | xargs -r rm -f
fi

echo "→ Ménage (tâches finies de plus de 3 jours, événements de plus de 30 jours)"
# Par paquets de 50 000 lignes, sans toucher aux tâches en cours. Une table absente est sautée.
# Tout ou rien (une seule transaction), et 30 min au plus : coupé en route, rien n'est effacé.
psql <<'SQL'
SET statement_timeout = '30min';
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
    for t in $TABLES; do
      # Table occupée depuis 30 s : on la saute, plutôt que de faire attendre Authentik derrière nous.
      psql -c "SET lock_timeout = '30s'" -c "VACUUM (FULL, ANALYZE) $t" || echo "  · $t : passée (occupée ?), ce sera pour la prochaine fois"
    done
  fi
fi
echo "→ Taille de la base après : $(taille)"
echo "✓ Ménage fini"
