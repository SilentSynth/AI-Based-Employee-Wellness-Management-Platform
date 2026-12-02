"""Bounded, process-local operational metrics. Never retain request text or tokens."""
from collections import deque
from datetime import datetime, timezone
from math import ceil
from threading import Lock
from time import time


class ApiMetrics:
    def __init__(self, capacity=10000):
        self.samples = deque(maxlen=capacity)
        self.active = {}
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.lock = Lock()

    def touch(self, user_id):
        now = time()
        with self.lock:
            self.active = {key: seen for key, seen in self.active.items() if seen >= now - 86400}
            self.active[user_id] = now

    def record(self, route, status, duration_ms):
        with self.lock:
            self.samples.append((time(), route, status, duration_ms))

    def forget(self, user_id):
        with self.lock:
            self.active.pop(user_id, None)

    @staticmethod
    def summarize(samples):
        durations = sorted(row[3] for row in samples)
        count = len(samples)
        errors = sum(row[2] >= 400 for row in samples)
        return {'requests': count, 'errors': errors,
                'server_errors': sum(row[2] >= 500 for row in samples),
                'error_rate_percent': round(errors / count * 100, 2) if count else None,
                'mean_ms': round(sum(durations) / count, 2) if count else None,
                'p95_ms': round(durations[max(0, ceil(count * .95) - 1)], 2) if count else None}

    def snapshot(self):
        cutoff = time() - 86400
        with self.lock:
            samples = [row for row in self.samples if row[0] >= cutoff]
            active = sum(seen >= cutoff for seen in self.active.values())
        routes = sorted({row[1] for row in samples})
        return {**self.summarize(samples), 'active_users': active,
                'started_at': self.started_at, 'capacity': self.samples.maxlen,
                'scope': f'This API process since startup, at most the latest {self.samples.maxlen:,} requests within 24 hours. Resets on restart; workers are separate.',
                'routes': [{'route': route, **self.summarize([row for row in samples if row[1] == route])} for route in routes]}


api_metrics = ApiMetrics()


class ApiMetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or not scope['path'].startswith('/api/') or scope['method'] == 'OPTIONS':
            return await self.app(scope, receive, send)
        from time import perf_counter
        started = perf_counter()
        status = 500

        async def capture(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            route = getattr(scope.get('route'), 'path', 'unmatched')
            api_metrics.record(f"{scope['method']} {route}", status, (perf_counter() - started) * 1000)
