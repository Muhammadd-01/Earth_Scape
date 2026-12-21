"""Storage abstraction: real HDFS through WebHDFS, or a local directory (reported as such).

Application code only uses the `Storage` interface with logical paths such as
`raw/weather/source=ghcn/year=2020/part-00000.csv`; they are resolved under HDFS_ROOT
(`/earthscape`) or under LOCAL_STORAGE_DIR.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterator

import httpx

from ..core.config import get_settings

log = logging.getLogger("earthscape.storage")

STANDARD_LAYOUT = [
    "raw/satellite", "raw/weather", "raw/sensors",
    "processed/temperature", "processed/precipitation", "processed/emissions",
    "analytics/trends", "analytics/correlations", "analytics/anomalies", "analytics/quality",
    "predictions", "reports", "models", "jobs", "backups",
    "secure",  # restricted datasets, Fernet-encrypted at rest (see services/crypto.py)
]


class StorageError(Exception):
    pass


@dataclass
class FileInfo:
    path: str
    name: str
    type: str  # FILE | DIRECTORY
    size: int
    modified: float
    replication: int | None = None
    owner: str | None = None
    permission: str | None = None


def clean_path(path: str) -> str:
    p = PurePosixPath("/" + path.strip().lstrip("/"))
    if ".." in p.parts:
        raise StorageError("path traversal is not allowed")
    return str(p).lstrip("/")


class Storage(ABC):
    kind: str
    description: str

    @abstractmethod
    def write_bytes(self, path: str, data: bytes, overwrite: bool = True) -> FileInfo: ...
    @abstractmethod
    def write_file(self, path: str, local: Path, overwrite: bool = True) -> FileInfo: ...
    @abstractmethod
    def read_bytes(self, path: str) -> bytes: ...
    @abstractmethod
    def stream(self, path: str, chunk: int = 1 << 20) -> Iterator[bytes]: ...
    @abstractmethod
    def list(self, path: str = "") -> list[FileInfo]: ...
    @abstractmethod
    def stat(self, path: str) -> FileInfo | None: ...
    @abstractmethod
    def delete(self, path: str, recursive: bool = False) -> bool: ...
    @abstractmethod
    def mkdirs(self, path: str) -> None: ...
    @abstractmethod
    def usage(self, path: str = "") -> dict[str, Any]: ...
    @abstractmethod
    def health(self) -> dict[str, Any]: ...
    @abstractmethod
    def absolute(self, path: str) -> str: ...

    def checksum(self, path: str) -> str:
        h = hashlib.sha256()
        for block in self.stream(path):
            h.update(block)
        return h.hexdigest()

    def ensure_layout(self) -> None:
        for d in STANDARD_LAYOUT:
            self.mkdirs(d)

    def walk_files(self, path: str) -> list[FileInfo]:
        out: list[FileInfo] = []
        for info in self.list(path):
            if info.type == "DIRECTORY":
                out.extend(self.walk_files(info.path))
            else:
                out.append(info)
        return out


class LocalStorage(Storage):
    kind = "local"
    description = "Local filesystem (development fallback, NOT distributed)"

    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)

    def _p(self, path: str) -> Path:
        return self.root / clean_path(path)

    def _info(self, p: Path) -> FileInfo:
        st = p.stat()
        rel = p.relative_to(self.root).as_posix()
        return FileInfo(rel, p.name, "DIRECTORY" if p.is_dir() else "FILE", 0 if p.is_dir() else st.st_size, st.st_mtime)

    def write_bytes(self, path, data, overwrite=True):
        p = self._p(path)
        if p.exists() and not overwrite:
            raise StorageError(f"{path} exists")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return self._info(p)

    def write_file(self, path, local, overwrite=True):
        p = self._p(path)
        if p.exists() and not overwrite:
            raise StorageError(f"{path} exists")
        p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, p)
        return self._info(p)

    def read_bytes(self, path):
        p = self._p(path)
        if not p.is_file():
            raise StorageError(f"{path} not found")
        return p.read_bytes()

    def stream(self, path, chunk=1 << 20):
        p = self._p(path)
        if not p.is_file():
            raise StorageError(f"{path} not found")
        with open(p, "rb") as f:
            while block := f.read(chunk):
                yield block

    def list(self, path=""):
        p = self._p(path)
        if not p.exists():
            raise StorageError(f"{path} not found")
        if p.is_file():
            return [self._info(p)]
        return sorted((self._info(c) for c in p.iterdir()), key=lambda i: (i.type != "DIRECTORY", i.name))

    def stat(self, path):
        p = self._p(path)
        return self._info(p) if p.exists() else None

    def delete(self, path, recursive=False):
        p = self._p(path)
        if not p.exists():
            return False
        if p.is_dir():
            if not recursive and any(p.iterdir()):
                raise StorageError("directory not empty")
            shutil.rmtree(p)
        else:
            p.unlink()
        return True

    def mkdirs(self, path):
        self._p(path).mkdir(parents=True, exist_ok=True)

    def usage(self, path=""):
        p = self._p(path)
        files = [f for f in p.rglob("*") if f.is_file()] if p.exists() else []
        total, used, free = shutil.disk_usage(self.root)
        return {"path": path or "/", "bytes": sum(f.stat().st_size for f in files), "files": len(files),
                "directories": sum(1 for f in p.rglob("*") if f.is_dir()) if p.exists() else 0,
                "capacity_bytes": total, "capacity_used_bytes": used, "capacity_free_bytes": free}

    def health(self):
        return {"backend": self.kind, "connected": self.root.exists(), "distributed": False,
                "description": self.description, "root": str(self.root)}

    def absolute(self, path):
        return str(self._p(path))


class WebHDFSStorage(Storage):
    kind = "hdfs"
    description = "Hadoop Distributed File System via WebHDFS"

    def __init__(self, url: str, user: str, root: str, timeout: float = 30.0) -> None:
        self.url = url.rstrip("/")
        self.user = user
        self.root = "/" + root.strip("/")
        self.client = httpx.Client(timeout=timeout, follow_redirects=False)

    def _fix_location(self, location: str | None) -> str | None:
        # DataNodes advertise "localhost"; on Windows that resolves to ::1 first and costs ~2 s per
        # request before falling back to IPv4, so pin the redirect to the NameNode's host.
        if location and "://localhost:" in location and "://localhost:" not in self.url:
            host = self.url.split("://", 1)[1].split(":", 1)[0]
            return location.replace("://localhost:", f"://{host}:", 1)
        return location

    def _hdfs(self, path: str) -> str:
        rel = clean_path(path)
        return f"{self.root}/{rel}" if rel else self.root

    def _url(self, path: str) -> str:
        return f"{self.url}/webhdfs/v1{self._hdfs(path)}"

    def _params(self, op: str, **extra) -> dict:
        return {"op": op, "user.name": self.user, **extra}

    def _check(self, r: httpx.Response, path: str) -> httpx.Response:
        if r.status_code >= 400:
            try:
                msg = r.json()["RemoteException"]["message"]
            except Exception:
                msg = r.text[:300]
            if r.status_code == 404:
                raise StorageError(f"{path} not found")
            raise StorageError(f"HDFS error {r.status_code}: {msg}")
        return r

    def _request(self, method: str, path: str, op: str, **kw) -> httpx.Response:
        params = self._params(op, **kw.pop("params", {}))
        try:
            return self._check(self.client.request(method, self._url(path), params=params, **kw), path)
        except httpx.HTTPError as e:
            raise StorageError(f"HDFS unreachable at {self.url}: {e}") from e

    def _create(self, path: str, content, overwrite: bool) -> FileInfo:
        r = self._request("PUT", path, "CREATE", params={"overwrite": str(overwrite).lower()})
        location = self._fix_location(r.headers.get("location"))
        if r.status_code != 307 or not location:
            raise StorageError(f"unexpected WebHDFS CREATE response {r.status_code}")
        try:
            r2 = self.client.put(location, content=content, headers={"Content-Type": "application/octet-stream"})
        except httpx.HTTPError as e:
            raise StorageError(f"DataNode unreachable: {e}") from e
        self._check(r2, path)
        info = self.stat(path)
        if info is None:
            raise StorageError(f"write to {path} not visible after upload")
        return info

    def write_bytes(self, path, data, overwrite=True):
        return self._create(path, data, overwrite)

    def write_file(self, path, local, overwrite=True):
        def gen():
            with open(local, "rb") as f:
                while block := f.read(1 << 20):
                    yield block
        return self._create(path, gen(), overwrite)

    def read_bytes(self, path):
        return b"".join(self.stream(path))

    def stream(self, path, chunk=1 << 20):
        r = self._request("GET", path, "OPEN")
        location = self._fix_location(r.headers.get("location"))
        if not location:
            raise StorageError("WebHDFS OPEN did not redirect")
        try:
            with self.client.stream("GET", location) as resp:
                self._check(resp, path)
                yield from resp.iter_bytes(chunk)
        except httpx.HTTPError as e:
            raise StorageError(f"DataNode unreachable: {e}") from e

    def _to_info(self, base: str, st: dict) -> FileInfo:
        name = st.get("pathSuffix") or PurePosixPath(base).name
        rel = clean_path(base)
        if st.get("pathSuffix"):
            rel = f"{rel}/{name}" if rel else name
        return FileInfo(rel, name, st["type"], st.get("length", 0), st.get("modificationTime", 0) / 1000,
                        st.get("replication"), st.get("owner"), st.get("permission"))

    def list(self, path=""):
        r = self._request("GET", path, "LISTSTATUS")
        items = [self._to_info(path, st) for st in r.json()["FileStatuses"]["FileStatus"]]
        return sorted(items, key=lambda i: (i.type != "DIRECTORY", i.name))

    def stat(self, path):
        try:
            r = self._request("GET", path, "GETFILESTATUS")
        except StorageError as e:
            if "not found" in str(e):
                return None
            raise
        st = r.json()["FileStatus"]
        st["pathSuffix"] = ""
        return self._to_info(path, st)

    def delete(self, path, recursive=False):
        r = self._request("DELETE", path, "DELETE", params={"recursive": str(recursive).lower()})
        return bool(r.json().get("boolean"))

    def mkdirs(self, path):
        self._request("PUT", path, "MKDIRS")

    def usage(self, path=""):
        r = self._request("GET", path, "GETCONTENTSUMMARY")
        cs = r.json()["ContentSummary"]
        out = {"path": self._hdfs(path), "bytes": cs["length"], "files": cs["fileCount"],
               "directories": cs["directoryCount"], "space_consumed_bytes": cs["spaceConsumed"]}
        try:
            jmx = self.client.get(f"{self.url}/jmx", params={"qry": "Hadoop:service=NameNode,name=FSNamesystemState"}).json()
            bean = jmx["beans"][0]
            out.update({"capacity_bytes": bean["CapacityTotal"], "capacity_used_bytes": bean["CapacityUsed"],
                        "capacity_free_bytes": bean["CapacityRemaining"], "live_datanodes": bean["NumLiveDataNodes"],
                        "dead_datanodes": bean["NumDeadDataNodes"]})
        except Exception as e:  # JMX is optional detail
            out["capacity_error"] = str(e)
        return out

    def health(self):
        try:
            r = self.client.get(f"{self.url}/jmx", params={"qry": "Hadoop:service=NameNode,name=NameNodeStatus"}, timeout=5)
            bean = r.json()["beans"][0]
            r2 = self.client.get(f"{self.url}/jmx", params={"qry": "Hadoop:service=NameNode,name=FSNamesystemState"}, timeout=5)
            fs = r2.json()["beans"][0]
            return {"backend": self.kind, "connected": True, "distributed": True, "description": self.description,
                    "url": self.url, "root": self.root, "state": bean.get("State"),
                    "live_datanodes": fs.get("NumLiveDataNodes"), "safe_mode": bool(fs.get("FSState") == "safeMode"),
                    "files_total": fs.get("FilesTotal"), "blocks_total": fs.get("BlocksTotal")}
        except Exception as e:
            return {"backend": self.kind, "connected": False, "distributed": True, "description": self.description,
                    "url": self.url, "error": str(e)}

    def absolute(self, path):
        return self._hdfs(path)

    def checksum(self, path):
        # Stream through the client so the hash is comparable with locally computed SHA-256 values.
        return super().checksum(path)


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        s = get_settings()
        if s.storage_backend == "hdfs":
            _storage = WebHDFSStorage(s.hdfs_url, s.hdfs_user, s.hdfs_root, s.hdfs_timeout_seconds)
        else:
            _storage = LocalStorage(Path(s.local_storage_dir))
    return _storage


def set_storage(storage: Storage | None) -> None:
    global _storage
    _storage = storage


def file_sha256(local: Path | BinaryIO) -> str:
    h = hashlib.sha256()
    if isinstance(local, Path):
        with open(local, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
    else:
        for block in iter(lambda: local.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()
