# GitHub Actions workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `visualizer-pages.yml` | push to `main` (and, until the merge, `claude/project-thread-7dbog2`) that changes `simulator/visualizer/**`; manual "Run workflow" | Publishes `simulator/visualizer` (static BVS-Vis page with example runs) on GitHub Pages: https://reginewendt.github.io/MEHLISSA/ |

## One-time setup

1. Settings > Pages > Build and deployment > Source: **GitHub Actions**.
2. Settings > Environments > `github-pages` > Deployment branches: allow `main`
   (and the working branch while it is used).

## Run it by hand

Actions tab > "Visualizer on GitHub Pages" > **Run workflow** (shown only once the
file is on `main`). Before that, open an earlier run and choose **Re-run jobs**.

## After the merge into main

Remove `claude/project-thread-7dbog2` from `branches:` in `visualizer-pages.yml`
and from the environment rule.

## Add a new example to the page

Export the run with `simulator/evaluation/bvsvis_export.py` into
`simulator/visualizer/examples/`, add an `<option>` for it in the "Example run"
list of `simulator/visualizer/index.html` (see `simulator/visualizer/README.md`);
the next push publishes it.
