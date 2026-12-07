import time

from django.db import Error as DatabaseError
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET

STARTED_AT = time.monotonic()


def _database_status():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return "unavailable"
    return "ok"


@require_GET
def live(request):
    return JsonResponse({"status": "ok"})


@require_GET
def health(request):
    database = _database_status()
    status_code = 200 if database == "ok" else 503
    return JsonResponse(
        {
            "status": "ok" if database == "ok" else "unavailable",
            "database": database,
            "uptime_seconds": int(time.monotonic() - STARTED_AT),
        },
        status=status_code,
    )


ready = health
