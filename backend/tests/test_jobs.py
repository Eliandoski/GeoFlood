import sys

import pytest

from app.jobs import LocalJobRunner


class Gateway:
    def __init__(self, pending=()):
        self.pending, self.failures, self.run_failures, self.queries = list(pending), [], [], []
        self.model_failures = []

    def rpc(self, name, params):
        targets = {"fail_job": self.failures, "fail_run": self.run_failures, "fail_model": self.model_failures}
        targets[name].append(params)

    def select(self, table, params):
        self.queries.append((table, params))
        if table == "import_jobs":
            return [{"id": job} for job in self.pending]
        return [{"id": {"analysis_runs": "calculo", "models": "modelo"}[table]}]


def runner(settings, gateway, script: str, timeout: int = 30) -> LocalJobRunner:
    command = [sys.executable, "-c", script]
    return LocalJobRunner(settings.model_copy(update={"job_timeout_seconds": timeout}), gateway, command)


def test_jobs_run_one_at_a_time_in_order(settings, tmp_path):
    log = tmp_path / "orden.txt"
    script = (
        f"import sys, time; f = open(r'{log}', 'a');"
        "f.write('inicio ' + sys.argv[1] + chr(10)); f.flush(); time.sleep(0.3);"
        "f.write('fin ' + sys.argv[1] + chr(10))"
    )
    gateway = Gateway()
    queue = runner(settings, gateway, script)
    for job in ("a", "b", "c"):
        assert queue.start(job) == f"local:{job}"
    queue.start("b")  # repetido mientras espera: no se duplica
    queue.wait()
    assert log.read_text().split("\n")[:-1] == ["inicio a", "fin a", "inicio b", "fin b", "inicio c", "fin c"]
    assert not gateway.failures


@pytest.mark.parametrize(
    "script,timeout,code",
    [("raise SystemExit(137)", 30, "worker_stopped"), ("import time; time.sleep(20)", 1, "timeout")],
)
def test_a_dead_or_slow_process_is_reported_and_the_queue_continues(settings, script, timeout, code):
    gateway = Gateway()
    queue = runner(settings, gateway, script, timeout)
    queue.start("a")
    queue.start("b")
    queue.wait()
    assert [(f["p_job"], f["p_code"], f["p_outcome"]) for f in gateway.failures] == [
        ("a", code, "failed"),
        ("b", code, "failed"),
    ]
    assert [(f["p_run"], f["p_code"]) for f in gateway.run_failures] == [("a", code), ("b", code)]
    assert [(f["p_model"], f["p_code"]) for f in gateway.model_failures] == [("a", code), ("b", code)]


def test_pending_jobs_are_recovered_after_a_restart(settings):
    gateway = Gateway(pending=["uno", "dos"])
    queue = runner(settings, gateway, "pass")
    assert queue.recover() == 4
    queue.wait()
    query = {"select": "id", "status": "eq.queued", "order": "created_at.asc"}
    assert gateway.queries == [(table, query) for table in ("import_jobs", "analysis_runs", "models")]
    assert not gateway.failures
