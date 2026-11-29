#!/usr/bin/env python3
"""Install reviewed Hermes capabilities on the explicitly selected host.

No credentials, model changes, daemon restarts, or automatic sends. Run without
--apply to inspect the plan. Existing modified files are never replaced.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "config" / "hermes-addons.json"
MAIL_SKILL = ROOT / "hermes-integration" / "skills" / "xiaonuan-mail"
MAX_DOWNLOAD = 64 * 1024 * 1024


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(argv, *, env=None, timeout=180) -> str:
    result = subprocess.run([str(v) for v in argv], env=env, text=True,
                            encoding="utf-8", capture_output=True, timeout=timeout)
    if result.returncode:
        # No environment, mail bodies, or authentication commands are printed.
        raise RuntimeError(f"{Path(str(argv[0])).name} {argv[1]} failed "
                           f"(exit {result.returncode}): {(result.stderr or result.stdout)[-1800:]}")
    return result.stdout.strip()


def atomic_new_or_equal(path: Path, content: bytes, mode=0o600) -> str:
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(f"Refusing symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_bytes() != content:
            raise ValueError(f"Existing file differs; preserved: {path}")
        return "present"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".addons-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(temp, mode)
        # Hard-link publication is exclusive, unlike a replacing rename.
        os.link(temp, path)
        return "installed"
    finally:
        temp.unlink(missing_ok=True)


def target_name(system=None, machine=None) -> str:
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    target = f"{machine}-{system}"
    if target not in ("x86_64-linux", "aarch64-linux", "x86_64-darwin",
                      "aarch64-darwin", "x86_64-windows"):
        raise ValueError(f"No reviewed Himalaya binary for {target}")
    return target


def verified_binary(archive: Path, expected: str, binary_name: str) -> bytes:
    data = archive.read_bytes()
    if len(data) > MAX_DOWNLOAD or digest(data) != expected:
        raise ValueError("Himalaya archive checksum mismatch; nothing executed")
    with tarfile.open(archive, "r:gz") as bundle:
        members = [m for m in bundle if m.name in (binary_name, "./" + binary_name)]
        if len(members) != 1 or not members[0].isfile() or members[0].size > MAX_DOWNLOAD:
            raise ValueError("Release archive does not contain one regular executable")
        # Never extract paths, symlinks or other archive members.
        with bundle.extractfile(members[0]) as stream:
            return stream.read(MAX_DOWNLOAD + 1)


def download(url: str, path: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as response:
        if not response.url.startswith("https://"):
            raise ValueError("Non-HTTPS release redirect")
        payload = response.read(MAX_DOWNLOAD + 1)
    if len(payload) > MAX_DOWNLOAD:
        raise ValueError("Release download exceeds size limit")
    atomic_new_or_equal(path, payload)


def install_binary(home: Path, tool: str, spec: dict) -> dict:
    target = target_name()
    name = tool + (".exe" if target.endswith("windows") else "")
    store = home / "tools" / "xiaonuan-addons" / f"{tool}-{spec['version']}"
    archive = store / f"{tool}.{target}.tgz"
    if any(p.is_symlink() for p in (archive, *archive.parents)):
        raise ValueError(f"Refusing symlink: {archive}")
    if not archive.exists():
        download(f"https://github.com/pimalaya/{tool}/releases/download/v{spec['version']}/{archive.name}", archive)
    data = verified_binary(archive, spec["sha256"][target], name)
    binary = store / "bin" / name
    action = atomic_new_or_equal(binary, data, 0o755)
    version = run([binary, "--version"], timeout=20)
    fields = version.splitlines()[0].split() if version else []
    if len(fields) < 2 or fields[0] != tool or fields[1].removeprefix("v") != spec["version"]:
        raise ValueError("Downloaded CLI reports an unexpected version")
    return {"action": action, "binary": str(binary), "sha256": digest(data), "version": version}


def install_mail(home: Path, manifest: dict) -> dict:
    dest = home / "skills" / "email" / "xiaonuan-mail"
    source_files = [p for p in MAIL_SKILL.rglob("*") if p.is_file()]
    for source in source_files:
        target_file = dest / source.relative_to(MAIL_SKILL)
        if any(p.is_symlink() for p in (target_file, *target_file.parents)):
            raise ValueError(f"Refusing symlink: {target_file}")
        if target_file.exists() and target_file.read_bytes() != source.read_bytes():
            raise ValueError(f"Existing mail skill differs; preserved: {target_file}")
    clients = {name: install_binary(home, name, manifest[name]) for name in ("himalaya", "ortie")}
    # Entry point last: incomplete copies are not advertised as a usable skill.
    for source in sorted(source_files, key=lambda p: p.name == "SKILL.md"):
        atomic_new_or_equal(dest / source.relative_to(MAIL_SKILL), source.read_bytes())
    return {"clients": clients, "accounts": "pending_user_authorization"}


@contextmanager
def install_lock(home: Path):
    path = home / ".xiaonuan-addons.lock"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        path.unlink()


def source_skill(source: Path, identifier: str) -> Path:
    if identifier.startswith("official/"):
        path = source / "optional-skills" / identifier[len("official/"):] / "SKILL.md"
        if not path.is_file():
            raise ValueError(f"Missing pinned source skill: {identifier}")
        return path
    paths = list((source / "skills").glob(f"*/{identifier}/SKILL.md"))
    if len(paths) != 1:
        raise ValueError(f"Ambiguous or missing pinned source skill: {identifier}")
    return paths[0]


def install(args) -> dict:
    home = Path(args.home).expanduser().resolve()
    source = Path(args.source).expanduser().resolve()
    cli = Path(args.hermes).expanduser().absolute()
    if not home.is_dir() or not (home / "config.yaml").is_file() or not cli.is_file():
        raise ValueError("Select an existing configured Hermes home and its executable")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    commit = run(["git", "-C", source, "rev-parse", "HEAD"])
    if commit != manifest["hermes_commit"]:
        raise ValueError("Hermes revision differs from reviewed manifest; review compatibility first")
    base = args.part in ("base", "all")
    accounts = args.part in ("accounts", "all")
    identifiers = (manifest["base_skills"] if base else []) + (manifest["account_skills"] if accounts else [])
    skill_sources = []
    for identifier in identifiers:
        skill_sources.append(source_skill(source, identifier).parent.relative_to(source))
    run(["git", "-C", source, "diff", "--quiet", "HEAD", "--", *skill_sources,
         "hermes_cli", "tools", "pm", "pyproject.toml", "uv.lock"])
    if accounts:
        target_name()
    plan = {"part": args.part, "home": str(home), "source_commit": commit,
            "skills": identifiers, "mail": accounts,
            "documents_environment": base, "apply": args.apply}
    print(json.dumps(plan, ensure_ascii=False, indent=2), flush=True)
    if not args.apply:
        return plan
    env = {**os.environ, "HERMES_HOME": str(home), "PYTHONUTF8": "1"}
    env["PATH"] = str(cli.parent) + os.pathsep + env.get("PATH", "")
    with install_lock(home):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ")
        backup = home / "backups" / f"addons-{args.part}-{stamp}"
        backup.mkdir(parents=True, mode=0o700)
        if (home / "skills").exists():
            shutil.copytree(home / "skills", backup / "skills", symlinks=True)
        receipt = {**plan, "backup": str(backup), "results": [], "status": "running"}
        try:
            for identifier in identifiers:
                output = run([cli, "skills", "install", identifier, "--yes"], env=env)
                name = identifier.rsplit("/", 1)[-1]
                found = list((home / "skills").glob(f"*/{name}/SKILL.md"))
                if not found:
                    raise RuntimeError(f"Skill {name} not present after CLI installation: {output[-500:]}")
                receipt["results"].append({"skill": identifier, "path": str(found[0]),
                                           "sha256": digest(found[0].read_bytes())})
                print(f"Verified skill: {name}", flush=True)
            if base:
                # PM resolves declared pins into an isolated side environment.
                docs_python = run([cli, "pm", "environment", "documents", "--extra", "documents",
                                   "--extra", "documents-pdf"], env=env, timeout=900)
                if not Path(docs_python).is_file():
                    raise RuntimeError("Hermes PM did not return a documents interpreter")
                run([docs_python, "-c", "import docx,pptx,openpyxl,pypdf,pdfplumber,pypdfium2,reportlab"], env=env)
                receipt["documents_python"] = docs_python
                print("Verified documents environment", flush=True)
                # Package-manager operation is pinned and a no-op if already current.
                run([cli, "pm", "install", "chromium"], env=env, timeout=900)
                receipt["browser"] = "package_present; live_probe_required"
            if accounts:
                receipt["mail"] = install_mail(home, manifest)
            receipt["status"] = "complete"
        except BaseException:
            receipt["status"] = "failed; completed steps preserved; rerun after resolving failure"
            raise
        finally:
            report = backup / "receipt.json"
            atomic_new_or_equal(report, (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode())
            print(f"Receipt: {report}", flush=True)
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", default="all", choices=("all", "base", "accounts"))
    parser.add_argument("--home", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--hermes", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        install(args)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"Installation stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
