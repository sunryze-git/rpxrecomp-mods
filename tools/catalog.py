#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Checks the mods of the catalog and writes its index."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tomllib
import unicodedata
from pathlib import Path

FORMAT = 1
MAX_BYTES = 100_000_000
MAX_FILES = 2_000
MAX_SUMMARY = 120
REQUIRED = ("author", "license", "source", "summary", "changes")
OPTIONAL = ("min_cafe",)
CHANGES = ("controls", "fixes", "frame-rate", "gameplay", "graphics", "hud", "sound", "text", "textures")
LICENSES = (
    "0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC-BY-4.0", "CC-BY-SA-4.0", "CC0-1.0",
    "GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later", "ISC", "LGPL-2.1-or-later",
    "LGPL-3.0-or-later", "MIT", "MPL-2.0", "Unlicense", "Zlib",
)  # fmt: skip
CODE_NAMES = (
    ".bat", ".cmd", ".com", ".dll", ".dylib", ".elf", ".exe", ".jar", ".js", ".msi", ".ps1", ".py", ".rpl", ".rpx",
    ".scr", ".sh", ".so", ".vbs", ".wasm",
)  # fmt: skip
# ELF (with .rpx and .rpl), macOS in either byte order and for several CPUs, archives of objects, scripts, Wasm.
CODE_STARTS = (
    b"\x7fELF", b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe", b"!<arch>\n", b"#!", b"\0asm",
)  # fmt: skip
# Names that Windows cannot store, or reads as something other than a file in the folder.
BAD_NAME = re.compile(r'[\x00-\x1f\x7f<>:"|?*\\]|[. ]$|^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)', re.IGNORECASE)


def list_files(mod: Path) -> tuple[dict[str, Path], list[str]]:
    """The files of a mod by their path in it, and what is wrong with their names and kinds."""
    files, problems, seen = {}, [], {}
    for path in sorted(mod.rglob("*")):
        name = path.relative_to(mod).as_posix()
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            problems.append(f"{name!r} is a link or a special file. Put the file itself there")
            continue
        if BAD_NAME.search(path.name) or not name.isprintable():
            problems.append(f"{name!r} is not a name that every system can store. Rename it")
        same = seen.setdefault(unicodedata.normalize("NFC", name).casefold(), name)
        if same != name:
            problems.append(f"{same!r} and {name!r} differ only in case. Rename or remove one")
        if path.is_file():
            files[name] = path
    return files, problems


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def is_code(path: Path) -> bool:
    if path.suffix.lower() in CODE_NAMES or re.search(r"\.so\.[0-9.]+$", path.name):
        return True
    with path.open("rb") as file:
        start = file.read(64)
        if start.startswith(b"MZ"):  # Text can start like this too. A program says where its real header is.
            file.seek(int.from_bytes(start[60:64], "little"))
            return file.read(2) in (b"PE", b"NE", b"LE", b"LX")
        return start.startswith(CODE_STARTS)


def read_manifest(rpxrecomp: str, mod: Path) -> dict[str, list[str]]:
    """What rpxrecomp reads from mod.toml. Raises ValueError with its message if it refuses the mod."""
    done = subprocess.run([rpxrecomp, "mod", str(mod)], capture_output=True, encoding="utf-8", timeout=60)
    if done.returncode:
        raise ValueError(done.stderr.strip().replace(f"{mod}/", ""))
    manifest = {}
    for line in done.stdout.removesuffix("\n").split("\n"):
        key, value = line.split("\t", 1)
        manifest.setdefault(key, []).append(value)
    return manifest


def read_entry(path: Path) -> tuple[dict, list[str]]:
    """What entry.toml says, and what is wrong with it."""
    try:
        entry = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return {}, [f"entry.toml cannot be read: {error}"]
    problems = [f"entry.toml has no {key}. Add it" for key in REQUIRED if key not in entry]
    problems += [f"entry.toml has an unknown key {key!r}. Remove it" for key in entry if key not in REQUIRED + OPTIONAL]
    for key in ("author", "license", "source", "summary", "min_cafe"):
        value = entry.get(key, "")
        if not isinstance(value, str) or not value.isprintable():
            problems.append(f"{key} in entry.toml must be one line of text in quotes")
            entry[key] = ""
        elif key in entry and not value.strip():
            problems.append(f"{key} in entry.toml is blank. Fill it in")
    if entry.get("license") and entry["license"] not in LICENSES:
        problems.append(f"the license {entry['license']!r} is not accepted. Use one of: {', '.join(LICENSES)}")
    if entry.get("source") and not re.fullmatch(r"https://[^\s/]+\.[^\s/]+(/\S*)?", entry["source"]):
        problems.append("source in entry.toml must be an https:// link to where the mod comes from")
    if len(entry.get("summary", "")) > MAX_SUMMARY:
        problems.append(f"summary in entry.toml is longer than {MAX_SUMMARY} characters. Shorten it")
    if entry.get("min_cafe") and not re.fullmatch(r"\d+\.\d+\.\d+", entry["min_cafe"], re.ASCII):
        problems.append("min_cafe in entry.toml must be a version such as 1.2.0")
    changes = entry.get("changes", [])
    if not isinstance(changes, list) or not changes and "changes" in entry or any(change not in CHANGES for change in changes):
        problems.append(f"changes in entry.toml must be a list of: {', '.join(CHANGES)}")
    return entry, problems


def numbers(version: str) -> tuple[int, ...]:
    return tuple(map(int, version.split(".")))


def check_mod(rpxrecomp: str, mod: Path, base: Path | None) -> tuple[dict, list[str]]:
    """The index entry of a mod, and what is wrong with it. The entry only counts if nothing is."""
    if mod.is_symlink() or not mod.is_dir():
        return {}, ["only folders of mods belong here. Remove it"]
    files, problems = list_files(mod)
    for name in ("mod.toml", "entry.toml"):
        if name not in files:
            problems.append(f"there is no {name}. Add it")
    if problems:
        return {}, problems  # Reading on could follow a link out of the folder.

    entry, problems = read_entry(files.pop("entry.toml"))
    for name, path in files.items():
        if is_code(path):
            problems.append(f"{name!r} is a program, a library or a script. The catalog does not take native code")
    if len(files) > MAX_FILES:
        problems.append(f"it has {len(files)} files. The limit is {MAX_FILES}")
    size = sum(path.stat().st_size for path in files.values())
    if size > MAX_BYTES:
        problems.append(f"its files take {size} bytes. The limit is {MAX_BYTES}")

    try:
        manifest = read_manifest(rpxrecomp, mod)
    except ValueError as error:
        return {}, [*problems, f"rpxrecomp cannot read it: {error}"]
    package, version, name = manifest["id"][0], manifest["version"][0], manifest["name"][0]
    if not package:
        problems.append("mod.toml has no id. Add the name of the folder")
    elif package != mod.name:
        problems.append(f"the id in mod.toml is {package!r}. It must be the name of the folder")
    if not version:
        problems.append("mod.toml has no version. Add one such as 1.0.0")
    if not name.isprintable():
        problems.append("name in mod.toml must be one line of text")
    titles = manifest.get("title_id", [])
    if not titles:
        problems.append("mod.toml has no title_ids. Add the game's")
    if manifest["enabled"][0] != "true":
        problems.append("mod.toml has enabled = false. Remove it, because an installed mod is on")
    for key in ("plugin", "code_hook"):
        if key in manifest:
            problems.append(f"mod.toml has {key}{'s' * (key != 'plugin')}. The catalog does not take native code")
    if "data_patch" in manifest and "program" not in manifest:
        problems.append("[data_patches] needs programs in mod.toml, the SHA-256 of each .rpx it is for")
    used = {"mod.toml", "LICENSE", "README.md", *manifest.get("patch", [])}
    for path in files:
        # Cafe removes mod.toml.previous, on some systems in any case.
        if (path not in used or path.casefold() == "mod.toml.previous") and not path.startswith("content/"):
            problems.append(f"nothing uses {path!r}. Remove it, name it in mod.toml or move it to content/")

    listed = [{"path": path, "size": file.stat().st_size, "sha256": digest(file)} for path, file in files.items()]
    if version and base and (base / mod.name).is_dir():
        old, _ = list_files(base / mod.name)
        old.pop("entry.toml", None)
        if {path: digest(file) for path, file in old.items()} != {file["path"]: file["sha256"] for file in listed}:
            before = read_manifest(rpxrecomp, base / mod.name)["version"][0]
            if numbers(version) <= numbers(before):
                problems.append(f"its files changed, so its version must be higher than {before}")

    index = {"id": package, "name": name, "version": version, "title_ids": titles}
    index["programs"] = manifest.get("program", [])
    index |= {key: entry[key] for key in REQUIRED + OPTIONAL if entry.get(key)}
    return index | {"files": listed}, problems


def check(rpxrecomp: str, mods: Path, base: Path | None) -> tuple[list[dict], list[str]]:
    """The index entries of all mods, and what is wrong with them."""
    index, problems = [], []
    for mod in sorted(mods.iterdir()):
        if mod.name == ".gitkeep":
            continue
        entry, found = check_mod(rpxrecomp, mod, base)
        index.append(entry)
        problems += [f"{mod.name}: {problem}" for problem in found]
    return index, problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "build"))
    parser.add_argument("output", type=Path, nargs="?", help="the index.json that build writes")
    parser.add_argument("--commit", help="the commit that build reads, where programs download the files")
    parser.add_argument("--mods", type=Path, default=Path(__file__).parent.parent / "mods")
    parser.add_argument("--base", type=Path, help="the mods folder before the change, to check that versions rise")
    parser.add_argument("--rpxrecomp", default="rpxrecomp", help="the rpxrecomp program, if it is not in PATH")
    args = parser.parse_args()
    if (args.command == "build") != (args.output is not None):
        parser.error("build needs the file to write, and check takes none")
    if args.command == "build" and not re.fullmatch("[0-9a-f]{40}", args.commit or ""):
        parser.error("build needs --commit with the whole hash of the commit")
    for folder in filter(None, (args.mods, args.base)):
        if not folder.is_dir():
            parser.error(f"{folder} is not a folder")
    try:
        index, problems = check(args.rpxrecomp, args.mods, args.base)
    except FileNotFoundError as error:
        parser.error(f"{error.filename} was not found. Give rpxrecomp's place with --rpxrecomp")
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    if args.output:
        text = json.dumps({"format": FORMAT, "commit": args.commit, "mods": index}, ensure_ascii=False, indent=1)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(f"{len(index)} mods are fine")
    return 0


if __name__ == "__main__":
    sys.exit(main())
