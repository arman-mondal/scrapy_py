"""
scheduler.py - Schedule and automate repetitive scraping jobs.
"""

import time
import logging
import threading
from datetime import datetime, timedelta
from typing import Callable, Optional, List, Dict, Any

logger = logging.getLogger(__name__)


class Job:
    """Represents a single scheduled scraping job."""

    def __init__(
        self,
        name: str,
        func: Callable,
        interval_seconds: float,
        args: tuple = (),
        kwargs: dict = None,
        max_runs: Optional[int] = None,
        on_error: Optional[Callable] = None,
    ):
        self.name = name
        self.func = func
        self.interval_seconds = interval_seconds
        self.args = args
        self.kwargs = kwargs or {}
        self.max_runs = max_runs
        self.on_error = on_error

        self.run_count = 0
        self.last_run: Optional[datetime] = None
        self.next_run: datetime = datetime.now()
        self.errors: List[Exception] = []
        self.results: List[Any] = []
        self._active = True

    def is_due(self) -> bool:
        return self._active and datetime.now() >= self.next_run

    def is_finished(self) -> bool:
        return self.max_runs is not None and self.run_count >= self.max_runs

    def execute(self) -> Any:
        """Run the job function and update tracking info."""
        try:
            logger.info(f"Running job '{self.name}' (run #{self.run_count + 1})")
            result = self.func(*self.args, **self.kwargs)
            self.results.append(result)
            self.run_count += 1
            self.last_run = datetime.now()
            self.next_run = datetime.now() + timedelta(seconds=self.interval_seconds)
            return result
        except Exception as e:
            self.errors.append(e)
            logger.error(f"Job '{self.name}' failed: {e}")
            if self.on_error:
                self.on_error(e)
            self.next_run = datetime.now() + timedelta(seconds=self.interval_seconds)
            raise

    def cancel(self):
        """Stop this job from running again."""
        self._active = False
        logger.info(f"Job '{self.name}' cancelled.")

    def __repr__(self):
        return (
            f"Job(name='{self.name}', interval={self.interval_seconds}s, "
            f"runs={self.run_count}, next_run='{self.next_run.strftime('%H:%M:%S')}')"
        )


class Scheduler:
    """
    Lightweight task scheduler for automating repetitive scraping tasks.

    Supports:
    - Interval-based scheduling (every N seconds/minutes/hours)
    - Max run limits
    - Background threading
    - Error callbacks
    - Job management (pause, cancel, status)

    Example:
        scheduler = Scheduler()

        @scheduler.every(minutes=5)
        def scrape_prices():
            scraper = Scraper()
            ...

        scheduler.run()
    """

    def __init__(self):
        self.jobs: Dict[str, Job] = {}
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def add_job(
        self,
        func: Callable,
        interval_seconds: float,
        name: Optional[str] = None,
        args: tuple = (),
        kwargs: dict = None,
        max_runs: Optional[int] = None,
        on_error: Optional[Callable] = None,
        run_immediately: bool = True,
    ) -> Job:
        """
        Register a function as a scheduled job.

        Args:
            func: The function to call
            interval_seconds: How often to call it (in seconds)
            name: Human-readable job name (defaults to function name)
            args: Positional args for func
            kwargs: Keyword args for func
            max_runs: Stop after this many runs (None = run forever)
            on_error: Callback(exception) called on failure
            run_immediately: Run once right away before scheduling

        Returns:
            Job object
        """
        job_name = name or func.__name__
        job = Job(
            name=job_name,
            func=func,
            interval_seconds=interval_seconds,
            args=args,
            kwargs=kwargs or {},
            max_runs=max_runs,
            on_error=on_error,
        )
        if not run_immediately:
            job.next_run = datetime.now() + timedelta(seconds=interval_seconds)

        self.jobs[job_name] = job
        logger.info(f"Registered job '{job_name}' every {interval_seconds}s")
        return job

    def every(
        self,
        seconds: float = 0,
        minutes: float = 0,
        hours: float = 0,
        **kwargs,
    ) -> Callable:
        """
        Decorator to schedule a function.

        Usage:
            @scheduler.every(minutes=10)
            def my_task():
                ...
        """
        interval = seconds + minutes * 60 + hours * 3600
        if interval <= 0:
            raise ValueError("Interval must be > 0. Provide seconds, minutes, or hours.")

        def decorator(func: Callable) -> Callable:
            self.add_job(func, interval_seconds=interval, **kwargs)
            return func

        return decorator

    def cancel(self, name: str):
        """Cancel a job by name."""
        if name in self.jobs:
            self.jobs[name].cancel()
        else:
            logger.warning(f"No job named '{name}'")

    def status(self) -> List[Dict]:
        """Return status of all jobs."""
        return [
            {
                "name": job.name,
                "active": job._active,
                "run_count": job.run_count,
                "error_count": len(job.errors),
                "last_run": job.last_run.isoformat() if job.last_run else None,
                "next_run": job.next_run.isoformat() if job._active else "cancelled",
                "interval_seconds": job.interval_seconds,
            }
            for job in self.jobs.values()
        ]

    def _tick(self):
        """Check all jobs and execute any that are due."""
        for job in list(self.jobs.values()):
            if job.is_finished():
                job.cancel()
                continue
            if job.is_due():
                try:
                    job.execute()
                except Exception:
                    pass  # Error already logged in job.execute()

    def run(self, blocking: bool = True, poll_interval: float = 1.0):
        """
        Start the scheduler.

        Args:
            blocking: If True, blocks the current thread.
                      If False, runs in a background thread.
            poll_interval: How often (seconds) to check for due jobs.
        """
        self._running = True
        logger.info("Scheduler started.")

        def loop():
            while self._running:
                self._tick()
                time.sleep(poll_interval)

        if blocking:
            try:
                loop()
            except KeyboardInterrupt:
                logger.info("Scheduler stopped by user.")
                self._running = False
        else:
            self._thread = threading.Thread(target=loop, daemon=True)
            self._thread.start()
            logger.info("Scheduler running in background thread.")

    def stop(self):
        """Stop the scheduler."""
        self._running = False
        logger.info("Scheduler stopped.")

    def run_once(self):
        """Run all due jobs exactly once (useful for testing)."""
        self._tick()

    def __repr__(self):
        return f"Scheduler(jobs={len(self.jobs)}, running={self._running})"
