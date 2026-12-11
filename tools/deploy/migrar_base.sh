#!/bin/bash
# Pone la base de PRODUCCIÓN al día: migraciones (Alembic) + datos base (unidades, planes, regiones).
# Ejecutar como el usuario del servicio, desde cualquier carpeta:
#   sudo -u rinocost -H /opt/rinocost/app/tools/deploy/migrar_base.sh
# Es idempotente: con la base ya al día no cambia nada. Con AUTO_CREATE_DB=0 la app no hace esto al arrancar,
# por eso el despliegue (deploy.sh) lo ejecuta antes de reiniciar el servicio.
set -euo pipefail

cd "$(dirname "$0")/../../backend"
set -a; . ./.env; set +a

case "${DATABASE_URL:-}" in
  postgresql*) ;;
  *) echo "DATABASE_URL no apunta a PostgreSQL: me detengo para no migrar otra base." >&2; exit 1 ;;
esac

# init_db imprime la URL de la base: se oculta la contraseña de la salida.
.venv/bin/python -m app.db.init_db 2>&1 | sed -E 's#(://[^:]+:)[^@]+@#\1***@#'
.venv/bin/alembic current 2>&1 | grep -v '^INFO' || true
