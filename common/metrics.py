import threading
import time
from collections import Counter

from django.http import HttpResponse

_lock = threading.Lock()
_counts = Counter()
_durations = Counter()


class MetricsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.perf_counter()
        response = self.get_response(request)
        elapsed = time.perf_counter() - started
        match = getattr(request, "resolver_match", None)
        path = match.route if match is not None else "unmatched"
        key = (request.method, path, str(response.status_code))
        with _lock:
            _counts[key] += 1
            _durations[key] += elapsed
        return response


def render_metrics():
    lines = [
        "# HELP http_requests_total HTTP requests handled by this process.",
        "# TYPE http_requests_total counter",
        "# HELP http_request_duration_seconds_sum Total request time.",
        "# TYPE http_request_duration_seconds_sum counter",
    ]
    with _lock:
        items = list(_counts.items())
        durations = dict(_durations)
    for (method, path, status_code), count in sorted(items):
        labels = (
            f'method="{method}",path="{path}",status="{status_code}"'
        )
        lines.append(f"http_requests_total{{{labels}}} {count}")
        total = durations[(method, path, status_code)]
        lines.append(
            f"http_request_duration_seconds_sum{{{labels}}} {total:.6f}"
        )
    return "\n".join(lines) + "\n"


def metrics(request):
    return HttpResponse(
        render_metrics(),
        content_type="text/plain; version=0.0.4",
    )
