"""Launch one bounded Cloud Run analysis job after reserving its allowance."""

import json
import logging
import re
from time import monotonic, sleep

import google.auth
from google.api_core.exceptions import GoogleAPICallError
from google.auth.transport.requests import AuthorizedSession

from .gpu_budget import MAX_WEEKLY_GPU_ORE, reserve_gpu_run

RUN_API = "https://run.googleapis.com/v2"
MAX_RESULT_BYTES = 4 * 1024 * 1024


class GpuAllowanceExhausted(Exception):
    pass


def launch_gpu_job(job, args, *, wait=True):
    if not re.fullmatch(r"projects/[a-z\d-]+/locations/[a-z\d-]+/jobs/[a-z\d-]+", job):
        raise ValueError("Invalid Cloud Run job name.")
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    with AuthorizedSession(credentials) as session:
        response = session.post(
            f"{RUN_API}/{job}:run",
            json={
                "overrides": {
                    "containerOverrides": [
                        {"args": ["-m", "fishreview.gpu_worker", *args]}
                    ],
                    "taskCount": 1,
                    "timeout": "240s",
                }
            },
            timeout=15,
            allow_redirects=False,
        )
        response.raise_for_status()
        operation = response.json()
        if "error" in operation:
            raise RuntimeError("GPU job failed.")
        if not wait:
            return
        name = operation["name"]
        if not re.fullmatch(
            r"projects/[a-z\d-]+/locations/[a-z\d-]+/operations/[a-zA-Z\d-]+", name
        ):
            raise ValueError("Invalid Cloud Run operation name.")
        deadline = monotonic() + 480
        while not operation.get("done"):
            if monotonic() >= deadline:
                raise TimeoutError("GPU job did not finish in time.")
            sleep(2)
            response = session.get(
                f"{RUN_API}/{name}", timeout=10, allow_redirects=False
            )
            response.raise_for_status()
            operation = response.json()
        if "error" in operation:
            raise RuntimeError("GPU job failed.")


def queue_gpu_analysis(db, bucket, record, lease, job, run_ore, project, signer):
    if not reserve_gpu_run(db, lease, weekly_ore=MAX_WEEKLY_GPU_ORE, run_ore=run_ore):
        raise GpuAllowanceExhausted
    launch_gpu_job(
        job,
        [
            bucket.name,
            record["object_path"],
            record["generation"],
            "--publish",
            project,
            signer,
            record["id"],
            lease,
        ],
        wait=False,
    )


def run_gpu_analysis(db, bucket, record, lease, job, run_ore):
    if not reserve_gpu_run(db, lease, weekly_ore=MAX_WEEKLY_GPU_ORE, run_ore=run_ore):
        raise GpuAllowanceExhausted
    output = f"gpu-analysis-results/{lease}.json"
    launch_gpu_job(
        job, [bucket.name, record["object_path"], record["generation"], output]
    )
    blob = bucket.blob(output)
    blob.reload(timeout=15)
    generation = int(blob.generation)
    try:
        if not 0 < blob.size <= MAX_RESULT_BYTES:
            raise ValueError("Invalid GPU result size.")
        data = blob.download_as_bytes(if_generation_match=generation, timeout=15)
        result = json.loads(data)
        if not isinstance(result, dict) or not isinstance(
            result.get("detections"), list
        ):
            raise TypeError("Invalid GPU result.")
        return result
    finally:
        try:
            blob.delete(if_generation_match=generation, timeout=10)
        except GoogleAPICallError:
            logging.getLogger(__name__).warning(
                "Could not remove temporary GPU result."
            )
