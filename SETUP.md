# Setup

1. Copy `README.md`, `assets/`, `scripts/` and `.github/` into your profile repo (`Abhi-2206/Abhi-2206`), then push to `main`.
2. Repo **Settings → Actions → General → Workflow permissions** → *Read and write*.
3. **Actions** tab → run **Update profile stats**, then **Contribution snake** once manually.
4. Optional: add a classic token with `read:user` as secret `GH_STATS_TOKEN` to count private contributions.

The SVGs in `assets/` currently hold demo data; the first workflow run replaces them with your real numbers.

Run locally:

```bash
GITHUB_TOKEN=ghp_xxx python scripts/generate_stats.py   # real data
python scripts/generate_stats.py --demo                 # fake data
```
