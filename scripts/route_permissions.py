import json, sys
sys.path.insert(0, ".")
from app.main import app
from app.core import deps
from fastapi.routing import APIRoute

def walk(dep):
    found, auth = [], False
    for d in dep.dependencies:
        c = d.call
        if getattr(c, "__name__", "") == "checker" and c.__closure__:
            for cell in c.__closure__:
                if isinstance(cell.cell_contents, tuple):
                    found += list(cell.cell_contents)
        if c is deps.get_current_user:
            auth = True
        f, a = walk(d)
        found += f; auth = auth or a
    return found, auth

def routes(rs, prefix=""):
    for r in rs:
        if isinstance(r, APIRoute):
            yield prefix, r
        elif hasattr(r, "original_router"):
            orr = r.original_router
            yield from routes(orr.routes, prefix + (getattr(orr, "prefix", "") or ""))

out = {}
for prefix, r in routes(app.routes):
    if True:
        f, a = walk(r.dependant)
        for m in r.methods:
            out[f"{m} {r.path if r.path.startswith(prefix) else prefix + r.path}"] = ", ".join(dict.fromkeys(f)) if f else ("authenticated" if a else "public")
json.dump(out, open(sys.argv[1], "w"), indent=0)
print(sum(v=="public" for v in out.values()), "public of", len(out))
