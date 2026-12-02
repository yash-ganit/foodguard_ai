import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import docker
from docker.errors import DockerException

PROJECT_NAME = os.getenv("COMPOSE_PROJECT_NAME", "foodguard_ai")
logger = logging.getLogger(__name__)
CORE_SERVICES = (
    "workflow_consumer",
    "outbox_publisher",
)


class ResourceCoordinator:
    def __init__(self) -> None:
        self.client = docker.from_env(timeout=30)
        self.lock = threading.Lock()
        self.ai_requests = 0

    def _container(self, service: str):
        containers = self.client.containers.list(
            all=True,
            filters={
                "label": [
                    f"com.docker.compose.project={PROJECT_NAME}",
                    f"com.docker.compose.service={service}",
                ]
            },
        )
        if not containers:
            raise RuntimeError(f"Compose service {service!r} was not found.")
        return containers[0]

    def _start(self, service: str) -> None:
        container = self._container(service)
        container.reload()
        if container.status != "running":
            container.start()
            logger.info("Started Compose service=%s", service)

    def _stop(self, service: str) -> None:
        container = self._container(service)
        container.reload()
        if container.status == "running":
            container.stop(timeout=15)
            logger.info("Stopped Compose service=%s", service)

    def _wait_healthy(self, service: str, timeout: int = 180) -> None:
        container = self._container(service)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            container.reload()
            state = container.attrs["State"]
            if state["Status"] != "running":
                raise RuntimeError(
                    f"Compose service {service!r} stopped before becoming healthy."
                )
            health = state.get("Health", {}).get("Status")
            if health == "healthy":
                logger.info("Compose service is healthy service=%s", service)
                return
            if health == "unhealthy":
                raise RuntimeError(f"Compose service {service!r} is unhealthy.")
            time.sleep(2)
        raise TimeoutError(f"Timed out waiting for {service!r} to become healthy.")

    def _create_topics(self) -> None:
        container = self._container("kafka_init")
        container.reload()
        if container.status != "running":
            container.start()
        result = container.wait(timeout=120)
        if result["StatusCode"] != 0:
            raise RuntimeError("Kafka topic initialization failed.")

    def _start_core(self) -> None:
        self._start("kafka")
        self._wait_healthy("kafka")
        self._create_topics()
        for service in CORE_SERVICES:
            self._start(service)

    def initialize(self) -> None:
        with self.lock:
            logger.info("Initializing core resource mode")
            self._stop("qwen3")
            self._start_core()
            logger.info("Core resource mode is ready")

    def start_ai(self) -> int:
        with self.lock:
            if self.ai_requests == 0:
                try:
                    for service in CORE_SERVICES:
                        self._stop(service)
                    self._stop("kafka")
                    self._start("qwen3")
                    self._wait_healthy("qwen3")
                except (DockerException, RuntimeError, TimeoutError):
                    logger.exception(
                        "Could not start AI resource mode; restoring core mode"
                    )
                    self._start_core()
                    raise
            self.ai_requests += 1
            logger.info("AI resource mode active requests=%d", self.ai_requests)
            return self.ai_requests

    def stop_ai(self) -> int:
        with self.lock:
            if self.ai_requests == 0:
                return 0
            self.ai_requests -= 1
            if self.ai_requests == 0:
                self._stop("qwen3")
                self._start_core()
            logger.info("AI resource mode released active_requests=%d", self.ai_requests)
            return self.ai_requests


class CoordinatorHandler(BaseHTTPRequestHandler):
    coordinator: ResourceCoordinator

    def _respond(self, status: int, body: dict[str, str | int]) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._respond(200, {"status": "ok"})
            return
        self._respond(404, {"detail": "Not found."})

    def do_POST(self) -> None:
        try:
            if self.path == "/ai/start":
                count = self.coordinator.start_ai()
                self._respond(200, {"mode": "ai", "active_requests": count})
            elif self.path == "/ai/stop":
                count = self.coordinator.stop_ai()
                self._respond(200, {"mode": "core", "active_requests": count})
            else:
                self._respond(404, {"detail": "Not found."})
        except (DockerException, RuntimeError, TimeoutError) as error:
            logging.exception("Could not switch FoodGuard resource mode.")
            self._respond(503, {"detail": str(error)})

    def log_message(self, format: str, *args: object) -> None:
        logging.info(format, *args)


def main() -> None:
    from logging_config import configure_logging

    configure_logging()
    logger.info("Starting FoodGuard resource coordinator")
    coordinator = ResourceCoordinator()
    coordinator.initialize()
    CoordinatorHandler.coordinator = coordinator
    ThreadingHTTPServer(("0.0.0.0", 8080), CoordinatorHandler).serve_forever()


if __name__ == "__main__":
    main()
