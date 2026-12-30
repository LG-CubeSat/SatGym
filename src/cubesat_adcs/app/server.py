"""Serve the app on this computer only."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import subprocess
import sys
import threading
import urllib.error
import urllib.request
import webbrowser
from importlib.resources import files
from pathlib import Path

import uvicorn
import yaml
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.routing import Mount, Route, WebSocketRoute
from starlette.staticfiles import StaticFiles
from starlette.websockets import WebSocket, WebSocketDisconnect

from cubesat_adcs.algorithms.library import TITLES
from cubesat_adcs.app.session import Session
from cubesat_adcs.config import ScenarioTemplate, cubesats
from cubesat_adcs.config.loader import presets

HERE = Path(str(files("cubesat_adcs") / "app"))
LOCAL = ["127.0.0.1", "localhost"]


def code_version() -> str:
    """Fingerprint of the code on disk, to notice a server that started before an update."""
    root, digest = HERE.parent, hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.suffix in (".py", ".js", ".html", ".css")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()[:16]


class Pages(StaticFiles):
    """Static files that the browser checks again each time, so that it never mixes versions."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def same_site(headers) -> bool:
    """Refuse other web pages that try to reach this server through the browser."""
    origin = headers.get("origin")
    return origin is None or origin == f"http://{headers.get('host')}"


class Hub:
    """Passes snapshots from the simulation thread to every open browser tab."""

    def __init__(self):
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: set[asyncio.Queue] = set()

    def publish(self, message: dict) -> None:
        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._spread, message)

    def _spread(self, message: dict) -> None:
        for q in self.queues:
            # A stalled tab loses samples and images, but nothing else.
            if q.qsize() < {"sample": 200, "frame": 5}.get(message["type"], math.inf):
                q.put_nowait(message)


class Validation:
    """Runs ``cubesat-adcs validate`` in the background."""

    def __init__(self, folders: list[Path]):
        self.folders, self.process, self.log = folders, None, []

    def start(self) -> None:
        if self.process and self.process.poll() is None:
            return
        self.log = []
        command = [sys.executable, "-m", "cubesat_adcs.cli", "validate", "--out", self.folders[0]]
        self.process = subprocess.Popen(
            [str(x) for x in command],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def _read(self, process) -> None:
        for line in process.stdout:
            if line.startswith(("PASS", "FAIL")):
                self.log.append(line.strip())

    def folder(self) -> Path | None:
        return next((f for f in self.folders if (f / "results.json").exists()), None)

    def report(self) -> dict:
        folder = self.folder()
        found = json.loads((folder / "results.json").read_text("utf-8")) if folder else {}
        images = sorted(p.name for p in folder.glob("*.png")) if folder else []
        running = self.process is not None and self.process.poll() is None
        return (
            {"checks": [], "finished": None}
            | found
            | {
                "images": images,
                "running": running,
                "log": self.log,
            }
        )


# Made by evaluation/spiking.py, star_spiking.py, defects.py, robust.py and figures.py.
STUDIES = Path("docs/benchmarks")
NAMES = {"everything": "none, all sensors work"}
PLOTS = {"spiking.png": "spiking", "defects.png": "defects", "outages.png": "robust"}


def filters() -> dict | None:
    """How the spiking filter did beside other methods on flights that training never saw."""
    path = STUDIES / "spiking" / "spiking.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text("utf-8"))
    data["results"] = [
        r | {"method": TITLES.get(r["method"], r["method"])} for r in data["results"]
    ]
    return data


def star_tracker() -> list[dict] | None:
    """The share of new star images that each method solved, at every level of noise."""
    path = STUDIES / "star_spiking" / "star_spiking.json"
    if not path.exists():
        return None
    from cubesat_adcs.evaluation.star_spiking import TITLES as names

    seen = [r for r in json.loads(path.read_text("utf-8"))["skies"] if r["view"] == "stars in view"]
    return [
        {"method": title}
        | {r["level"]: [r["right"], r["median_arcsec"]] for r in seen if r["method"] == name}
        for name, title in names.items()
    ]


def fault_tolerance() -> list[dict] | None:
    """How often each estimator was within 1 degree while sensors were missing or failed."""
    path = STUDIES / "robust" / "robust.json"
    if not path.exists():
        return None
    rows = json.loads(path.read_text("utf-8"))["rows"]
    # While the trouble lasts, or the whole flight if it is there from the start.
    passing = {r["case"] for r in rows if r["span"] == "trouble"}
    out: dict[str, dict] = {}
    for r in rows:
        if r["span"] == ("trouble" if r["case"] in passing else "flight"):
            out.setdefault(r["case"], {"case": NAMES.get(r["case"], r["case"])})[r["method"]] = [
                r["within_1"],
                r["median_deg"],
            ]
    return list(out.values())


def benchmark(folders: list[Path]) -> list[dict]:
    """One row per task and method: median error and failures at each level."""
    path = next((f / "results.json" for f in folders if (f / "results.json").exists()), None)
    rows: dict[tuple, dict] = {}
    for r in json.loads(path.read_text("utf-8"))["results"] if path else []:
        name = r["method"].removeprefix("pointing+")
        title = TITLES.get(name, name)
        row = rows.setdefault((r["task"], name), {"task": r["task"], "method": title})
        unit = "deg_s" if "median_deg_s" in r else "deg"
        error = r[f"median_{unit}"]
        row["unit"] = "°/s" if unit == "deg_s" else "°"
        # A method that never answered has no error, which JSON cannot hold as NaN.
        row[r["level"]] = [None if math.isnan(error) else error, r["failure_rate"]]
    return list(rows.values())


def create_app(scenarios: Path = Path("configs/scenarios")) -> Starlette:
    hub = Hub()
    validation = Validation([Path("runs/validation"), Path("docs/validation")])
    session = Session(hub.publish)
    started = code_version()

    async def index(request: Request):
        # Files are asked for under an address that changes with their content, because browsers
        # may otherwise use an old copy for hours.
        text = (HERE / "static" / "index.html").read_text(encoding="utf-8")
        text = text.replace("<head>", f'<head>\n<base href="/at/{code_version()}/">')
        return HTMLResponse(text, headers={"Cache-Control": "no-store"})

    def version(request: Request):
        return JSONResponse({"running": started, "outdated": code_version() != started})

    async def list_scenarios(request: Request):
        items = []
        for path in sorted(scenarios.glob("*.yaml")):
            text = path.read_text(encoding="utf-8")
            first = text.splitlines()[0] if text else ""
            about = first.removeprefix("#").strip() if first.startswith("#") else ""
            try:  # whether it describes a whole spacecraft instead of naming a CubeSat
                own = not ScenarioTemplate.load(path).craft
            except (ValueError, TypeError, OSError, yaml.YAMLError):  # shows when it is loaded
                own = False
            items.append({"name": path.stem, "about": about, "yaml": text, "own": own})
        return JSONResponse({"scenarios": items, "presets": presets()})

    async def list_cubesats(request: Request):
        items = []
        for name, path in cubesats.cubesats().items():
            try:
                given = cubesats.flatten(cubesats.read(name))
            except (TypeError, yaml.YAMLError):
                continue  # a file someone is still writing must not hide the others
            own = path.parent != cubesats.shipped_dir()
            items.append({"name": name, "own": own, "given": given})
        return JSONResponse({"cubesats": items, "form": cubesats.form()})

    async def estimate_cubesat(request: Request):
        """Fill in what is missing, without saving anything."""
        if not same_site(request.headers):
            return JSONResponse({"error": "cross-site request"}, 403)
        try:
            craft = cubesats.complete(cubesats.unflatten((await request.json())["given"]))
            cubesats.check(craft)
        except (ValueError, TypeError) as e:
            return JSONResponse({"error": cubesats.explain(e)}, 422)
        return JSONResponse({"values": craft.values, "why": craft.why, "warnings": craft.warnings})

    async def save_cubesat(request: Request):
        if not same_site(request.headers):
            return JSONResponse({"error": "cross-site request"}, 403)
        body = await request.json()
        try:
            parameters = cubesats.unflatten(body["given"])
            path = cubesats.save(str(body["name"]), parameters, bool(body.get("replace")))
        except FileExistsError as e:
            return JSONResponse({"error": str(e), "exists": True}, 409)
        except (ValueError, TypeError) as e:
            return JSONResponse({"error": cubesats.explain(e)}, 422)
        return JSONResponse({"name": path.stem, "file": str(path)})

    async def progress(request: Request):
        phases = yaml.safe_load((HERE / "progress.yaml").read_text(encoding="utf-8"))
        results = benchmark([Path("runs/bench"), Path("docs/benchmarks/algorithms")])
        return JSONResponse(
            {
                "phases": phases,
                "validation": validation.report(),
                "benchmark": results,
                "spiking": filters(),
                "star_tracker": star_tracker(),
                "fault_tolerance": fault_tolerance(),
            }
        )

    async def validate(request: Request):
        if not same_site(request.headers):
            return JSONResponse({"error": "cross-site request"}, 403)
        validation.start()
        return JSONResponse(validation.report())

    async def plot(request: Request):
        folder, name = validation.folder(), request.path_params["name"]
        if name in PLOTS:
            folder = STUDIES / PLOTS[name]
        if folder is None or name not in {p.name for p in folder.glob("*.png")}:
            return JSONResponse({"error": "not found"}, 404)
        return FileResponse(folder / name, headers={"Cache-Control": "no-cache"})

    async def live(ws: WebSocket):
        if not same_site(ws.headers):
            await ws.close(1008)
            return
        await ws.accept()
        hub.loop = asyncio.get_running_loop()
        q: asyncio.Queue = asyncio.Queue()
        for message in session.greeting():
            q.put_nowait(message)
        hub.queues.add(q)

        async def send():
            while True:
                await ws.send_text(json.dumps(await q.get(), separators=(",", ":")))

        sender = asyncio.create_task(send())
        try:
            while True:
                command = await ws.receive_json()
                if command.get("cmd") == "quit":
                    continue
                session.commands.put(command | {"folder": str(scenarios)})
        except (WebSocketDisconnect, json.JSONDecodeError):
            pass
        finally:
            hub.queues.discard(q)
            sender.cancel()

    app = Starlette(
        routes=[
            Route("/", index),
            Route("/api/scenarios", list_scenarios),
            Route("/api/version", version),
            Route("/api/cubesats", list_cubesats),
            Route("/api/cubesats", save_cubesat, methods=["POST"]),
            Route("/api/cubesats/estimate", estimate_cubesat, methods=["POST"]),
            Route("/api/progress", progress),
            Route("/api/validate", validate, methods=["POST"]),
            Route("/api/plots/{name}", plot),
            WebSocketRoute("/api/live", live),
            Mount("/at/{version}", Pages(directory=HERE / "static")),
            Mount("/", Pages(directory=HERE / "static")),
        ],
        middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=[*LOCAL, "testserver"])],
    )
    app.state.session = session
    return app


def serve(port: int = 8050, browser: bool = True) -> None:
    url = f"http://127.0.0.1:{port}"
    page = f"{url}/?{code_version()}"  # a new address, so the browser shows no old copy
    try:
        with urllib.request.urlopen(f"{url}/api/version", timeout=5) as reply:
            outdated = json.load(reply)["outdated"]
    except urllib.error.HTTPError:
        outdated = True  # from before the app could tell its version
    except OSError:
        outdated = None  # nothing there yet
    if outdated:
        raise SystemExit(
            f"An older version of the app is still running at {url}. "
            "Stop it with Ctrl+C in its terminal, then start again."
        )
    if outdated is False:
        print(f"Already running at {url}")
        if browser:
            webbrowser.open(page)
        return
    app = create_app()
    print(f"CubeSat simulator: {url}  (Ctrl+C to stop)", flush=True)
    if browser:
        threading.Timer(1.0, webbrowser.open, [page]).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    finally:
        app.state.session.close()
