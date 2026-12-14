"""Dateline on Modal: the container from the Dockerfile (a HydraDB node and the web app), kept warm.

    make space                              # assembles deploy/space/ with the graph archive
    modal secret create dateline ANTHROPIC_API_KEY=...
    modal deploy deploy/modal_app.py

Modal prints the public URL. One container serves every visitor, so the app's per-visitor and
daily limits hold. Kept warm, it costs about a dollar a day of Modal's free monthly credit.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import modal

SPACE = Path(__file__).parent / "space"

# Modal starts the container itself and runs it as root, so the image is the Dockerfile's
# without its USER and ENTRYPOINT lines; the function below runs the same start script.
dockerfile = SPACE / "Dockerfile.modal"
if SPACE.exists():
    lines = (SPACE / "Dockerfile").read_text(encoding="utf-8").splitlines()
    dockerfile.write_text("\n".join(l for l in lines if not l.startswith(("USER 1000", "ENTRYPOINT"))) + "\n", encoding="utf-8")

image = modal.Image.from_dockerfile(dockerfile, context_dir=SPACE, add_python="3.12")
app = modal.App("dateline")


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("dateline")],
    cpu=1.0,
    memory=2048,
    min_containers=1,
    max_containers=1,
    timeout=24 * 60 * 60,
)
@modal.concurrent(max_inputs=100)
@modal.web_server(7860, startup_timeout=600)
def web() -> None:
    subprocess.Popen(["/home/app/start.sh"])
