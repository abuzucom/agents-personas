import time

from jobs import queue, worker


def test_worker_drains_queue():
    worker.start()
    queue.put("job-1")
    time.sleep(0.5)
    assert queue.empty()
