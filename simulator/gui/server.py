#!/usr/bin/env python3
"""MEHLISSA GUI: a small local web interface for MEHLISSA 2.0.

Start from anywhere:
    python3 simulator/gui/server.py [--port 8765] [--bin PATH] [--no-browser]

The server only listens on 127.0.0.1. It uses the Python standard library
only; the browser page draws all charts itself.

What it does
  * lists the transport configs in configs/ and the options of the
    simulator. The options are read from src/experiments/start-mehlissa.cc
    at start-up, so options added to the simulator appear in the GUI
    without changes here (under "further options").
  * starts runs (one process per seed, at most --jobs in parallel) with the
    working directory simulator/run, as run_comparison.sh does, and
    stores everything of a run in gui_runs/<id>/:
        manifest.json   options, command lines, git commit, times, status
        manifest.txt    "duration: N" line read by evaluation/compare_models.py
        runtime.csv     model,seed,wall-clock seconds
        <model>_s<seed>.log, <model>_s<seed>_{entries,halfcircuits}.csv,
        sim_s<seed>.csv (particle positions, optional), gw_s<seed>.csv
  * evaluates runs with the functions of evaluation/compare_models.py
    (circulation time, portal share, coverage, regional distribution) and
    evaluation/flow_report.py, and compares several runs,
  * exports a run for the visualizer (evaluation/bvsvis_export.py) and opens it.

The simulator itself is not changed; the GUI only calls it.
"""
import argparse
import csv
import datetime
import glob
import importlib.util
import json
import mimetypes
import os
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))          # simulator
REPO = os.path.normpath(os.path.join(ROOT, ".."))
CONFIGS = os.path.join(ROOT, "configs")
TOOLS = os.path.join(ROOT, "evaluation")
WORKDIR = os.path.join(ROOT, "run")     # config paths are relative to this
RUNS = os.path.join(ROOT, "gui_runs")
STATIC = os.path.join(HERE, "static")
VISUALIZER = os.path.join(ROOT, "visualizer")
SOURCE = os.path.join(ROOT, "src", "experiments", "start-mehlissa.cc")

# Options the server sets itself for every run (output files go into the
# run folder; --config is the selected config).
MANAGED = {"config", "simFile", "gwFile", "flowLog", "seed"}

# ---------------------------------------------------------------- options


def parse_options(source=SOURCE):
    """Options of the Mehlissa executable from its boost::program_options
    block: list of {name, type, default, help} in source order."""
    text = open(source, encoding="utf-8").read()
    a = text.index("add_options()")
    b = text.index("po::variables_map", a)
    block = re.sub(r"//[^\n]*", "", text[a:b])
    block = re.sub(r"\s+", " ", block)
    pat = re.compile(
        r'\(\s*"(\w+)"\s*,\s*po::value<([\w: ]+)>\(&\w+\)\s*'
        r'(?:->\s*default_value\((.*?)\)\s*)?,\s*((?:"(?:[^"\\]|\\.)*"\s*)+)\)')
    out = []
    for m in pat.finditer(block):
        name, typ, default, helps = m.groups()
        helptext = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', helps))
        typ = typ.strip()
        default = (default or "").strip()
        if typ == "string":
            default = default.strip('"')
        out.append({"name": name, "type": typ, "default": default,
                    "help": "" if helptext == name else helptext})
    return out


def check_value(opt, value):
    """Validates a value for an option; returns it as string or raises."""
    v = str(value).strip()
    t = opt["type"]
    if t == "bool":
        if v.lower() in ("1", "true", "yes"):
            return "1"
        if v.lower() in ("0", "false", "no"):
            return "0"
        raise ValueError(f"{opt['name']}: expected true/false")
    if t in ("int", "unsigned int"):
        if not re.fullmatch(r"-?\d+", v) or (t != "int" and v.startswith("-")):
            raise ValueError(f"{opt['name']}: expected an integer")
        return v
    if t == "double":
        try:
            float(v)
        except ValueError:
            raise ValueError(f"{opt['name']}: expected a number") from None
        return v
    if "\n" in v or "\0" in v:
        raise ValueError(f"{opt['name']}: invalid text")
    return v


# ---------------------------------------------------------------- configs


def read_cfg(path):
    """option=value lines and the leading comment block of a config."""
    values, comment, in_header = {}, [], True
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if s.startswith("#"):
            if in_header:
                comment.append(s.lstrip("# "))
            continue
        if not s:
            continue
        in_header = False
        s = s.split("#")[0].strip()
        if "=" in s:
            k, v = (x.strip() for x in s.split("=", 1))
            values[k] = v
    return values, " ".join(comment)


def model_name(cfg_file):
    """Name used for the run files; evaluation/compare_models.py looks the
    config up as configs/transport_<name>.cfg."""
    stem = os.path.splitext(os.path.basename(cfg_file))[0]
    return stem[len("transport_"):] if stem.startswith("transport_") else stem


def vis_model(values):
    """Model key of the visualizer for a config (None if unknown)."""
    net = values.get("networkFile", "../../models/bp3d/vessels_closed.csv")
    if "vessels_closed" in net:
        return "bp3d"
    if "95_vasculature" in net:
        return "old95"
    return None


CFG_NAME = re.compile(r"(variants/)?[\w-]+\.cfg")


def config_path(name):
    """Path of a config given as file name, variants/ allowed (nothing else)."""
    if not CFG_NAME.fullmatch(name or ""):
        raise ValueError(f"unknown config {name}")
    return os.path.join(CONFIGS, name)


def list_configs():
    """All configs: main scenarios in configs/, then configs/variants/,
    with model, comment and option values."""
    out = []
    for path in (sorted(glob.glob(os.path.join(CONFIGS, "*.cfg")))
                 + sorted(glob.glob(os.path.join(CONFIGS, "variants", "*.cfg")))):
        values, comment = read_cfg(path)
        out.append({"file": os.path.relpath(path, CONFIGS),
                    "model": model_name(path),
                    "description": comment, "values": values,
                    "visModel": vis_model(values)})
    return out


# ---------------------------------------------------------------- vessels

BP3D_MODEL = os.path.join(REPO, "models", "bp3d")
OLD95_MODEL = os.path.join(REPO, "models", "old95")
_vessel_cache = {}


def short_name(names):
    """Most specific readable name of a BP3D mesh: a name with side
    (left/right) if there is one, otherwise the first name."""
    alts = [n.strip() for n in names.split("|") if n.strip()]
    side = [a for a in alts if a.startswith(("left ", "right "))]
    if side:
        # the OBJ headers cut long names: "left median cubit" ->
        # "left median cubital vein" if the generic name is present
        word, rest = side[0].split(" ", 1)
        full = [a for a in alts if a.startswith(rest) and len(a) > len(rest)]
        return f"{word} {full[0]}" if full else side[0]
    return (alts or [""])[0]


def read_network(path):
    """{id: (kind, start, end)} of a vessel CSV."""
    out = {}
    for row in csv.reader(open(path)):
        if row and row[0].strip():
            out[int(row[0])] = (int(row[1]),
                                tuple(round(float(x), 4) for x in row[2:5]),
                                tuple(round(float(x), 4) for x in row[5:8]))
    return out


def vessel_table(values):
    """Names of all vessels of a config's network and the injection sites
    resolved to vessel IDs. Cached per network file."""
    net = os.path.normpath(os.path.join(
        WORKDIR, values.get("networkFile", "../../models/bp3d/vessels_closed.csv")))
    if net in _vessel_cache:
        return _vessel_cache[net]
    network = read_network(net)
    model = vis_model(values)
    names, files = {}, {}
    if model == "old95":
        names = {int(r["ID"]): r["Name"] for r in csv.DictReader(open(
            os.path.join(OLD95_MODEL, "95_names.csv")))}
    elif model == "bp3d":
        fnames = {r["bp3d_file"]: r["names"] for r in csv.DictReader(open(
            os.path.join(BP3D_MODEL, "bp3d_file_names.csv")))}
        for r in csv.DictReader(open(os.path.join(
                BP3D_MODEL, "vessels_closed_meta.csv"))):
            vid = int(r["ID"])
            if r["bp3d_file"] in fnames:
                files[vid] = fnames[r["bp3d_file"]]
                names[vid] = short_name(fnames[r["bp3d_file"]])
            else:
                names[vid] = r["label"] or r["origin"]
    vessels = [[vid, names.get(vid, ""), network[vid][0]]
               for vid in sorted(network)]
    sites = []
    spec = json.load(open(os.path.join(HERE, "injection_sites.json")))
    for site in spec["sites"]:
        vid = None
        if model == "old95":
            vid = site.get("old95")
        elif model == "bp3d":
            vid = upstream_segment(network, files, site["bp3d"], site["kind"])
        if vid is not None and vid in network:
            sites.append({"key": site["key"], "label": site["label"],
                          "id": vid, "name": names.get(vid, "")})
    _vessel_cache[net] = {"model": model, "vessels": vessels, "sites": sites}
    return _vessel_cache[net]


def upstream_segment(network, files, match, kind):
    """Most upstream segment (in flow direction) of all segments whose mesh
    carries every name in match['names'] (and a name starting with
    match['side'] if given). Upstream = longest chain of following
    segments within the selection."""
    def ok(names):
        alts = [a.strip() for a in names.split("|")]
        return (all(n in alts for n in match["names"])
                and (not match.get("side") or any(
                    a.startswith(match["side"] + " ") for a in alts)))
    sel = {v for v, n in files.items()
           if ok(n) and network[v][0] == kind}
    if not sel:
        return None
    by_start = {}
    for v in sel:
        by_start.setdefault(network[v][1], []).append(v)
    depth = {}

    def chain(v, seen=()):
        if v in depth:
            return depth[v]
        nxt = [w for w in by_start.get(network[v][2], []) if w not in seen]
        depth[v] = 1 + max((chain(w, seen + (v,)) for w in nxt), default=0)
        return depth[v]
    return max(sorted(sel), key=chain)


# ---------------------------------------------------------------- helpers


def git_info():
    """Commit, branch and uncommitted changes of the repository (for the run manifest)."""
    def g(*args):
        try:
            return subprocess.run(["git", "-C", ROOT] + list(args),
                                  capture_output=True, text=True,
                                  timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    return {"commit": g("rev-parse", "HEAD"),
            "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
            "dirty": bool(g("status", "--porcelain", "--untracked-files=no"))}


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def tail(path, n=4000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - n))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def load_tool(name):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(TOOLS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- runs


class Runner:
    """Starts and tracks simulator processes. One Run = one config with
    one or more seeds; the run folder is the only state on disk."""

    def __init__(self, binary, jobs):
        self.binary = binary
        self.jobs = max(1, jobs)
        self.lock = threading.Lock()
        self.procs = {}          # run id -> {seed: Popen}
        self.stopped = set()
        self.build = {"state": "idle", "log": ""}
        os.makedirs(RUNS, exist_ok=True)

    # -- reading
    def manifest(self, rid):
        with open(os.path.join(RUNS, rid, "manifest.json")) as f:
            return json.load(f)

    def write_manifest(self, rid, m):
        path = os.path.join(RUNS, rid, "manifest.json")
        with open(path + ".tmp", "w") as f:
            json.dump(m, f, indent=1)
        os.replace(path + ".tmp", path)

    def progress(self, rid, m):
        """Simulated seconds per seed, read from the logs ("<t>s" lines)."""
        out = {}
        for s in m["seeds"]:
            t = 0
            for line in tail(os.path.join(RUNS, rid,
                                          f"{m['model']}_s{s}.log")).splitlines():
                mm = re.fullmatch(r"(\d+)s", line.strip())
                if mm:
                    t = int(mm.group(1))
            out[str(s)] = t
        return out

    def status(self, rid):
        """Manifest of a run with progress and file list."""
        m = self.manifest(rid)
        if m["status"] == "running" and rid not in self.procs:
            m["status"] = "interrupted"   # server was restarted
        m["progress"] = self.progress(rid, m)
        m["id"] = rid
        files = sorted(os.listdir(os.path.join(RUNS, rid)))
        m["files"] = files
        m["visFiles"] = [f for f in files if f.startswith("bvsvis_")]
        return m

    def list(self):
        """Status of all runs, newest first."""
        out = []
        for rid in sorted(os.listdir(RUNS), reverse=True):
            if os.path.isfile(os.path.join(RUNS, rid, "manifest.json")):
                try:
                    out.append(self.status(rid))
                except (OSError, ValueError, KeyError):
                    pass
        return out

    # -- starting
    def command(self, cfg_file, options, seed, rid, model, positions):
        """Command line of one seed; output files go into the run folder."""
        d = os.path.join(RUNS, rid)
        cmd = [self.binary, "--config", os.path.join(CONFIGS, cfg_file),
               "--seed", str(seed)]
        for k, v in options.items():
            cmd += ["--" + k, v]
        cmd += ["--flowLog", os.path.join(d, f"{model}_s{seed}"),
                "--simFile",
                os.path.join(d, f"sim_s{seed}.csv") if positions else "none",
                "--gwFile", os.path.join(d, f"gw_s{seed}.csv")]
        return cmd

    def start(self, req, known):
        """Checks a run request, writes the manifest and starts the seeds in a thread."""
        cfg_file = req["config"]
        if not os.path.isfile(config_path(cfg_file)):
            raise ValueError(f"unknown config {cfg_file}")
        if not self.binary or not os.path.isfile(self.binary):
            raise ValueError("Mehlissa executable not found, build it first")
        options = {}
        for k, v in (req.get("options") or {}).items():
            if k in MANAGED:
                raise ValueError(f"{k} is set by the GUI")
            if k not in known:
                raise ValueError(f"unknown option {k}")
            options[k] = check_value(known[k], v)
        seeds = sorted({int(s) for s in req.get("seeds", [1])})
        if not seeds or len(seeds) > 1000 or min(seeds) < 0:
            raise ValueError("seeds: 1 to 1000 non-negative integers")
        values, _ = read_cfg(os.path.join(CONFIGS, cfg_file))
        duration = int(options.get("simulationDuration",
                                   values.get("simulationDuration",
                                              known["simulationDuration"]["default"])))
        particles = int(options.get("numOfParticles",
                                    values.get("numOfParticles",
                                               known["numOfParticles"]["default"])))
        model = model_name(cfg_file)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        rid = f"{stamp}_{model}"
        n = 1
        while os.path.exists(os.path.join(RUNS, rid)):
            n += 1
            rid = f"{stamp}_{model}_{n}"
        os.makedirs(os.path.join(RUNS, rid))
        positions = bool(req.get("positions"))
        m = {"model": model, "config": cfg_file,
             "configValues": values, "visModel": vis_model(
                 dict(values, **options)),
             "options": options, "seeds": seeds, "duration": duration,
             "particles": particles, "positions": positions,
             "note": str(req.get("note", ""))[:500],
             "git": git_info(), "created": now(), "status": "running",
             "workdir": WORKDIR, "jobs": self.jobs,
             "commands": {str(s): self.command(cfg_file, options, s, rid,
                                               model, positions)
                          for s in seeds},
             "returncodes": {}}
        self.write_manifest(rid, m)
        with open(os.path.join(RUNS, rid, "manifest.txt"), "w") as f:
            f.write(f"date: {m['created']}\ncommit: {m['git']['commit']}\n"
                    f"seeds: {','.join(map(str, seeds))}, particles: "
                    f"{particles}, duration: {duration} s\nmodels: {model}\n"
                    f"extra options: {options}\n")
        open(os.path.join(RUNS, rid, "runtime.csv"), "w").close()
        with self.lock:
            self.procs[rid] = {}
        threading.Thread(target=self._run, args=(rid, m), daemon=True).start()
        return rid

    def _run(self, rid, m):
        """Runs the seeds of a run, at most self.jobs at a time, and records exit codes."""
        os.makedirs(WORKDIR, exist_ok=True)
        d = os.path.join(RUNS, rid)
        pending = list(m["seeds"])
        running = {}
        codes = {}
        while pending or running:
            while pending and len(running) < self.jobs and rid not in self.stopped:
                s = pending.pop(0)
                log = open(os.path.join(d, f"{m['model']}_s{s}.log"), "w")
                p = subprocess.Popen(m["commands"][str(s)], cwd=WORKDIR,
                                     stdout=log, stderr=subprocess.STDOUT)
                running[s] = (p, log, time.time())
                with self.lock:
                    self.procs[rid][s] = p
            if rid in self.stopped:
                pending = []
            for s, (p, log, t0) in list(running.items()):
                if p.poll() is not None:
                    log.close()
                    codes[str(s)] = p.returncode
                    with open(os.path.join(d, "runtime.csv"), "a") as f:
                        f.write(f"{m['model']},{s},{time.time() - t0:.3f}\n")
                    del running[s]
            time.sleep(0.2)
        m = self.manifest(rid)
        m["returncodes"] = codes
        m["finished"] = now()
        failed = [s for s, c in codes.items() if c != 0]
        if rid in self.stopped:
            m["status"] = "stopped"
        elif failed:
            m["status"] = "failed"
        else:
            m["status"] = "done"
        # MEHLISSA reports errors on stdout and still exits with 0
        for s in m["seeds"]:
            if "Exception" in tail(os.path.join(d, f"{m['model']}_s{s}.log")):
                m["status"] = "failed"
        self.write_manifest(rid, m)
        with self.lock:
            self.procs.pop(rid, None)
            self.stopped.discard(rid)

    def stop(self, rid):
        """Terminates the running seeds of a run."""
        with self.lock:
            if rid not in self.procs:
                return False
            self.stopped.add(rid)
            for p in self.procs[rid].values():
                if p.poll() is None:
                    p.terminate()
        return True

    def delete(self, rid):
        if rid in self.procs:
            raise ValueError("run is still active")
        path = os.path.join(RUNS, rid)
        if os.path.isfile(os.path.join(path, "manifest.json")):
            shutil.rmtree(path)

    # -- building
    def start_build(self):
        """Builds the simulator with CMake in a background thread."""
        if self.build["state"] == "running":
            return
        self.build = {"state": "running", "log": ""}

        def work():
            bdir = os.path.join(ROOT, "build")
            steps = [["cmake", "-S", os.path.join(ROOT, "src"), "-B", bdir,
                      "-DCMAKE_BUILD_TYPE=Release"],
                     ["cmake", "--build", bdir, "--target", "Mehlissa",
                      "-j", str(os.cpu_count() or 2)]]
            for cmd in steps:
                self.build["log"] += "$ " + " ".join(cmd) + "\n"
                try:
                    p = subprocess.run(cmd, capture_output=True, text=True)
                except OSError as e:
                    self.build["log"] += f"{e}\n"
                    self.build["state"] = "failed"
                    return
                self.build["log"] += p.stdout[-6000:] + p.stderr[-6000:]
                if p.returncode != 0:
                    self.build["state"] = "failed"
                    return
            self.binary = os.path.join(ROOT, "bin", "Mehlissa")
            self.build["state"] = "done" if os.path.isfile(self.binary) \
                else "failed"
        threading.Thread(target=work, daemon=True).start()


# ---------------------------------------------------------------- analysis


def run_prefixes(rid, m):
    d = os.path.join(RUNS, rid)
    return [os.path.join(d, f"{m['model']}_s{s}") for s in m["seeds"]
            if os.path.isfile(os.path.join(d, f"{m['model']}_s{s}_entries.csv"))]


def network_of(m):
    values = dict(m["configValues"], **m["options"])
    net = values.get("networkFile", "../../models/bp3d/vessels_closed.csv")
    trans = values.get("transitionsFile", "../../models/old95/95_transitions.csv")
    return (os.path.normpath(os.path.join(WORKDIR, net)),
            os.path.normpath(os.path.join(WORKDIR, trans)),
            int(values.get("leftHeart", 2)), int(values.get("rightHeart", 58)))


def analyse(runner, rid):
    """Metrics of one run (all seeds) with evaluation/compare_models.py."""
    cm = load_tool("compare_models")
    m = runner.manifest(rid)
    if m["status"] != "done":
        raise ValueError("run is not finished")
    net, _, left, right = network_of(m)
    lengths = cm.vessel_lengths(net)
    meta_path = os.path.join(BP3D_MODEL,
                             "vessels_closed_meta.csv")
    meta = {int(r["ID"]): r for r in csv.DictReader(open(meta_path))} \
        if m["visModel"] == "bp3d" else {}
    region = cm.region_of("old95" if m["visModel"] == "old95" else m["model"],
                          meta)
    runs = []
    for p in run_prefixes(rid, m):
        try:
            runs.append(cm.analyse_run(p, left, right, lengths, region,
                                       m["duration"]))
        except (ValueError, ZeroDivisionError, statistics.StatisticsError) as e:
            raise ValueError(f"{os.path.basename(p)}: too few circuits for "
                             f"the metrics ({e}); run longer or with more "
                             "particles") from None
    if not runs:
        raise ValueError("no flow logs found")
    res = {"id": rid, "model": m["model"], "seeds": [r["seed"] for r in runs],
           "vessels": len(lengths),
           "vessel_length_m": sum(l for _, l in lengths.values()) / 100,
           "groups": cm.GROUPS, "times": runs[0]["times"]}
    for key in ["full_median", "full_mean", "systemic_median",
                "pulmonary_median", "two_beds_share", "coverage_vessels",
                "coverage_length"]:
        res[key] = cm.mean_sd([r[key] for r in runs])
    res["no_bed_total"] = sum(r["no_bed"] for r in runs)
    res["region_share"] = {g: cm.mean_sd([r["region_share"][g] for r in runs])
                           for g in cm.GROUPS}
    n = len(res["times"])
    res["coverage_curve_length"] = [
        sum(r["coverage_curve_length"][i] for r in runs) / len(runs)
        for i in range(n)]
    res["coverage_curve_vessels"] = [
        sum(r["coverage_curve_vessels"][i] for r in runs) / len(runs)
        for i in range(n)]
    res["full"] = [x for r in runs for x in r["full"]]
    rt = [float(r[2]) for r in csv.reader(open(os.path.join(
        RUNS, rid, "runtime.csv"))) if r]
    res["runtime_s"] = cm.mean_sd(rt) if rt else (0, 0)
    # per-seed table next to the logs (small, CSV)
    with open(os.path.join(RUNS, rid, "metrics_per_seed.csv"), "w",
              newline="") as f:
        w = csv.writer(f)
        keys = ["full_median", "full_mean", "systemic_median",
                "pulmonary_median", "two_beds_share", "no_bed",
                "coverage_vessels", "coverage_length"]
        w.writerow(["seed"] + keys + [f"share_{g}" for g in cm.GROUPS])
        for r in runs:
            w.writerow([r["seed"]] + [r[k] for k in keys]
                       + [r["region_share"][g] for g in cm.GROUPS])
    json.dump({k: v for k, v in res.items() if k != "full"},
              open(os.path.join(RUNS, rid, "metrics.json"), "w"), indent=1)
    return res


def flow_report(runner, rid, seed):
    """Runs evaluation/flow_report.py for one seed of a run; returns and stores the text."""
    m = runner.manifest(rid)
    net, trans, left, right = network_of(m)
    cmd = [sys.executable, os.path.join(TOOLS, "flow_report.py"),
           "--vessels", net, "--transitions", trans,
           "--log", os.path.join(RUNS, rid, f"{m['model']}_s{seed}"),
           "--left", str(left), "--right", str(right)]
    if m["visModel"] == "bp3d":
        cmd += ["--meta", os.path.join(BP3D_MODEL,
                                       "vessels_closed_meta.csv")]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=WORKDIR)
    text = p.stdout + p.stderr
    with open(os.path.join(RUNS, rid, f"flow_report_s{seed}.txt"), "w") as f:
        f.write(text)
    return text


def export_vis(runner, rid, seed, every, particles):
    """Converts the particle positions of one seed to a visualizer file."""
    m = runner.manifest(rid)
    src = os.path.join(RUNS, rid, f"sim_s{seed}.csv")
    if not os.path.isfile(src):
        raise ValueError("this run has no particle positions (option "
                         "'save positions for the visualizer')")
    if not m["visModel"]:
        raise ValueError("the visualizer has no model for this network")
    name = f"bvsvis_s{seed}_every{every}" + (f"_p{particles}" if particles
                                             else "") + ".csv"
    out = os.path.join(RUNS, rid, name)
    cmd = [sys.executable, os.path.join(TOOLS, "bvsvis_export.py"), src, out,
           "--model", m["visModel"], "--every", str(every)]
    if particles:
        cmd += ["--particles", str(particles)]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise ValueError(p.stderr[-2000:] or "export failed")
    url = ("/visualizer/index.html?model=" + m["visModel"] + "&file="
           + urllib.parse.quote(f"/runs/{rid}/{name}"))
    return {"file": name, "url": url, "log": p.stdout[-2000:]}


# ---------------------------------------------------------------- HTTP

RID = re.compile(r"^[\w.-]+$")


class Handler(BaseHTTPRequestHandler):
    server_version = "MehlissaGUI/1.0"

    def log_message(self, fmt, *args):
        if self.server.verbose:
            super().log_message(fmt, *args)

    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path):
        if not os.path.isfile(path):
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if path.endswith((".log", ".cfg")):
            ctype = "text/plain"
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def static(self, base, rel):
        path = os.path.normpath(os.path.join(base, rel))
        if not path.startswith(os.path.normpath(base) + os.sep):
            self.send_error(403)
            return
        self.send_file(path)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(url.path)
        q = urllib.parse.parse_qs(url.query)
        st = self.server.state
        try:
            if path in ("/", "/index.html"):
                return self.send_file(os.path.join(STATIC, "index.html"))
            if path.startswith("/static/"):
                return self.static(STATIC, path[len("/static/"):])
            if path.startswith("/visualizer/"):
                return self.static(VISUALIZER, path[len("/visualizer/"):])
            if path.startswith("/runs/"):
                return self.static(RUNS, path[len("/runs/"):])
            if path == "/api/info":
                r = st.runner
                return self.send_json({
                    "binary": r.binary,
                    "binaryFound": bool(r.binary and os.path.isfile(r.binary)),
                    "git": git_info(), "jobs": r.jobs, "root": ROOT,
                    "runsDir": RUNS, "build": r.build})
            if path == "/api/options":
                return self.send_json(st.options)
            if path == "/api/configs":
                return self.send_json(list_configs())
            if path == "/api/vessels":
                values, _ = read_cfg(config_path(q.get("config", [""])[0]))
                return self.send_json(vessel_table(values))
            if path.startswith("/api/configs/"):
                return self.send_file(config_path(path[len("/api/configs/"):]))
            if path == "/api/runs":
                return self.send_json(st.runner.list())
            m = re.fullmatch(r"/api/runs/([^/]+)", path)
            if m and RID.match(m.group(1)):
                rid = m.group(1)
                s = st.runner.status(rid)
                seed = q.get("log", [None])[0]
                if seed is not None:
                    s["log"] = tail(os.path.join(
                        RUNS, rid, f"{s['model']}_s{int(seed)}.log"), 6000)
                return self.send_json(s)
            self.send_error(404)
        except (OSError, ValueError, KeyError) as e:
            self.send_json({"error": str(e)}, 400)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        st = self.server.state
        # requests from other sites must not start processes
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlparse(origin).hostname not in (
                "127.0.0.1", "localhost"):
            return self.send_json({"error": "forbidden origin"}, 403)
        try:
            req = self.body()
            if path == "/api/runs":
                rid = st.runner.start(req, st.known)
                return self.send_json({"id": rid})
            if path == "/api/build":
                st.runner.start_build()
                return self.send_json(st.runner.build)
            if path == "/api/compare":
                ids = [i for i in req.get("ids", []) if RID.match(i)]
                return self.send_json([analyse(st.runner, i) for i in ids])
            m = re.fullmatch(r"/api/runs/([^/]+)/(\w+)", path)
            if m and RID.match(m.group(1)):
                rid, action = m.groups()
                if action == "stop":
                    return self.send_json({"stopped": st.runner.stop(rid)})
                if action == "delete":
                    st.runner.delete(rid)
                    return self.send_json({"deleted": rid})
                if action == "analyse":
                    return self.send_json(analyse(st.runner, rid))
                if action == "flowreport":
                    return self.send_json({"text": flow_report(
                        st.runner, rid, int(req.get("seed", 1)))})
                if action == "visualize":
                    return self.send_json(export_vis(
                        st.runner, rid, int(req.get("seed", 1)),
                        max(1, int(req.get("every", 1))),
                        int(req.get("particles") or 0)))
                if action == "saveconfig":
                    return self.send_json(save_config(st, rid, req))
            self.send_error(404)
        except (OSError, ValueError, KeyError, TypeError) as e:
            self.send_json({"error": str(e)}, 400)


def save_config(st, rid, req):
    """Writes the options of a run as a new config in configs/ (so that it
    can be used with run_comparison.sh as well)."""
    name = re.sub(r"[^\w-]", "", str(req.get("name", "")))
    if not name:
        raise ValueError("name required")
    target = os.path.join(CONFIGS, f"transport_{name}.cfg")
    if os.path.exists(target):
        raise ValueError(f"{os.path.basename(target)} exists already")
    m = st.runner.manifest(rid)
    src = os.path.join(CONFIGS, m["config"])
    if not os.path.exists(src):  # run from before the move to variants/
        src = os.path.join(CONFIGS, "variants", m["config"])
    lines = open(src, encoding="utf-8").read().rstrip("\n").split("\n")
    lines.insert(0, f"# Saved from the MEHLISSA GUI, based on {m['config']} "
                 f"with: {m['options'] or 'no changes'}")
    for k, v in m["options"].items():
        lines = [ln for ln in lines
                 if ln.split("=")[0].strip() != k]
        lines.append(f"{k} = {v}")
    with open(target, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return {"file": os.path.basename(target)}


class State:
    def __init__(self, binary, jobs):
        self.options = parse_options()
        self.known = {o["name"]: o for o in self.options}
        self.runner = Runner(binary, jobs)


def find_binary(given):
    for c in [given, os.environ.get("MEHLISSA_BIN"),
              os.path.join(ROOT, "bin", "Mehlissa")]:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return os.path.join(ROOT, "bin", "Mehlissa")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bin", help="path of the Mehlissa executable "
                    "(default simulator/bin/Mehlissa)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1),
                    help="seeds run in parallel")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    srv.state = State(find_binary(args.bin), args.jobs)
    srv.verbose = args.verbose
    url = f"http://127.0.0.1:{args.port}/"
    print(f"MEHLISSA GUI on {url} (Ctrl+C to stop)")
    print(f"  executable: {srv.state.runner.binary}"
          + ("" if os.path.isfile(srv.state.runner.binary) else " (missing)"))
    print(f"  runs: {RUNS}")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for rid in list(srv.state.runner.procs):
            srv.state.runner.stop(rid)


if __name__ == "__main__":
    main()
