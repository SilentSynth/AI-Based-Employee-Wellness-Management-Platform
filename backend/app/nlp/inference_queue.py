"""Bounded FIFO micro-batching. No text or prediction cache is retained."""
from concurrent.futures import Future
from queue import Queue, Empty, Full
from threading import Lock, Thread
from time import monotonic


class InferenceBusy(RuntimeError):
    pass


class InferenceQueue:
    def __init__(self, infer, batch_size=8, wait_ms=4, capacity=32):
        self.infer = infer
        self.batch_size = batch_size
        self.wait_seconds = wait_ms / 1000
        self.queue = Queue(maxsize=capacity)
        self.lock = Lock()
        self.worker = None
        self.closed = False

    def submit(self, text):
        future = Future()
        with self.lock:
            if self.closed:
                raise InferenceBusy('Emotion inference is stopping. Please retry.')
            try:
                self.queue.put_nowait((text, future))
            except Full:
                raise InferenceBusy('Emotion inference is busy. Please retry shortly.') from None
            if self.worker is None:
                self.worker = Thread(target=self._run, name='emotion-inference', daemon=True)
                self.worker.start()
        return future

    def close(self):
        with self.lock:
            self.closed = True
        if self.worker is not None:
            self.worker.join()

    def _run(self):
        while True:
            try:
                batch = [self.queue.get(timeout=.05)]
            except Empty:
                if self.closed:
                    return
                continue
            deadline = monotonic() + self.wait_seconds
            while len(batch) < self.batch_size:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                try:
                    batch.append(self.queue.get(timeout=remaining))
                except Empty:
                    break
            self._execute(batch)
            batch.clear()  # An idle worker must not retain the last users' text.

    def _execute(self, batch):
        try:
            results = self.infer([text for text, _ in batch])
            if len(results) != len(batch):
                raise RuntimeError('Inference batch/result length mismatch')
            for (_, future), result in zip(batch, results):
                if not future.cancelled():
                    future.set_result(result)
        except Exception as error:
            for _, future in batch:
                if not future.cancelled():
                    future.set_exception(error)
        finally:
            for _ in batch:
                self.queue.task_done()
