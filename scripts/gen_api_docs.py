"""Generate docs/API_DOCUMENTATION.md from the live OpenAPI schema plus permission annotations in router source."""
import json, re, sys
from pathlib import Path
root = Path(sys.argv[2])
PERMS = json.load(open(sys.argv[3]))
spec = json.load(open(sys.argv[1], encoding="utf-8"))
# map "METHOD path" -> permission by scanning routers
perm = {}
prefixes = {}
for f in (root / "backend/app/routers").glob("*.py"):
    src = f.read_text(encoding="utf-8")
    for var, pre in re.findall(r'(\w+)\s*=\s*APIRouter\(prefix="([^"]*)"', src):
        prefixes[(f.name, var)] = pre
    for m in re.finditer(r'@(\w+)\.(get|post|put|patch|delete|websocket)\("([^"]*)"[^\n]*\)\n(?:@[^\n]*\n)*async def \w+\(([^)]*(?:\([^)]*\)[^)]*)*)\)', src):
        var, meth, path, args = m.groups()
        pre = prefixes.get((f.name, var), "")
        p = re.search(r'require\("([^"]+)"\)', args)
        auth = "current_user" in args or "get_current_user" in args
        perm[(meth.upper(), pre + path)] = p.group(1) if p else ("authenticated" if auth else None)
out = ["# API Documentation — EarthScape Climate Agency", "",
       "Generated from the running application's OpenAPI schema (`GET /openapi.json`; interactive docs at `/docs`).",
       "Permissions come from the `require(...)` dependency on each route; the backend enforces them on every request.",
       "`public` = no token needed; `authenticated` = any signed-in user (object-level checks may apply, e.g. analysts only see their own tickets).", "",
       "Authentication: `Authorization: Bearer <access token>` (15 min) obtained from `POST /api/auth/login`; the refresh token is an httpOnly cookie (`es_refresh`, path `/api/auth`) rotated on every `POST /api/auth/refresh`.",
       "Errors are JSON `{\"detail\": \"message\", \"errors\"?: [{field, message}]}` with 400/401/403/404/409/413/422/423/429/5xx status codes.", "",
       "WebSocket: `GET /ws?token=<access token>` — channels `stream` (sensor events, ANALYST+), `jobs` (job_status/job_progress), `notifications` (alert, notification), `system`.", ""]
groups = {}
for path, ops in spec["paths"].items():
    for meth, op in ops.items():
        tag = (op.get("tags") or ["other"])[0]
        groups.setdefault(tag, []).append((path, meth.upper(), op))
for tag in sorted(groups):
    out += [f"## {tag}", "", "| Method | Path | Permission | Description |", "|---|---|---|---|"]
    for path, meth, op in sorted(groups[tag], key=lambda x: (x[0], x[1])):
        p = PERMS[f"{meth} {path}"]
        desc = (op.get("description") or op.get("summary") or "").strip().split("\n")[0].replace("|", "\\|")
        out.append(f"| {meth} | `{path}` | {p} | {desc} |")
    out.append("")
(root / "docs/API_DOCUMENTATION.md").write_text("\n".join(out), encoding="utf-8")
print(sum(len(v) for v in groups.values()), "ops;", sum(1 for k,v in perm.items()), "router matches")
