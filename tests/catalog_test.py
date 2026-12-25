#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Tests tools/catalog.py with invented mods. RPXRECOMP names the rpxrecomp program if it is not in PATH."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMIT = "0123456789" * 4
RPXRECOMP = os.environ.get("RPXRECOMP", "rpxrecomp")


class CatalogTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.mods = self.root / "mods"
        shutil.copytree(ROOT / "tests/good", self.mods)
        self.patch, self.data, self.content = (
            self.mods / f"sample-{name}" for name in ("cemu-patch", "data-patch", "content")
        )

    def run_tool(self, *args):
        tool = [sys.executable, ROOT / "tools/catalog.py", *args, "--mods", self.mods, "--rpxrecomp", RPXRECOMP]
        return subprocess.run(tool, capture_output=True, text=True)

    def accepts(self, *args):
        done = self.run_tool("check", *args)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def refuses(self, message, *args):
        """One problem is reported, and it is this one."""
        done = self.run_tool("check", *args)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
        self.assertIn(message, done.stderr)

    def edit(self, path, old, new):
        text = path.read_text()
        self.assertEqual(text.count(old), 1)
        path.write_text(text.replace(old, new))

    def test_good_mods(self):
        self.accepts()

    @unittest.skipUnless("MODSTORE_TEST" in os.environ, "MODSTORE_TEST does not name rpxrecomp's modstore_test")
    def test_cafe_imports_good_mods(self):
        subprocess.run([os.environ["MODSTORE_TEST"], *self.mods.iterdir()], check=True)

    def test_folder_is_the_id(self):
        self.patch.rename(self.mods / "other")
        self.refuses("other: the id in mod.toml is 'sample-cemu-patch'")

    def test_missing_manifest_values(self):
        for line, message in (
            ('id = "sample-content"\n', "has no id"),
            ('version = "0.1.0"\n', "has no version"),
            ('title_ids = ["0005000012340000"]\n', "has no title_ids"),
        ):
            with self.subTest(message):
                before = (self.content / "mod.toml").read_text()
                self.edit(self.content / "mod.toml", line, "")
                self.refuses(message)
                (self.content / "mod.toml").write_text(before)

    def test_mods_are_on(self):
        with (self.content / "mod.toml").open("a") as file:
            file.write("enabled = false\n")
        self.refuses("has enabled = false")

    def test_build_needs_a_commit(self):
        for args in ((), ("--commit", "main")):
            done = self.run_tool("build", self.root / "index.json", *args)
            self.assertEqual(done.returncode, 2)
            self.assertIn("build needs --commit", done.stderr)

    def test_unreadable_manifest(self):
        self.edit(self.content / "mod.toml", "0.1.0", "0.1")
        self.refuses("rpxrecomp cannot read it: mod.toml: invalid version at line 3")

    def test_missing_entry_values(self):
        entry = self.content / "entry.toml"
        lines = entry.read_text().splitlines(keepends=True)
        for key in ("author", "license", "source", "summary", "changes"):
            with self.subTest(key):
                entry.write_text("".join(line for line in lines if not line.startswith(key)))
                self.refuses(f"entry.toml has no {key}")

    def test_bad_entry_values(self):
        entry = self.content / "entry.toml"
        good = entry.read_text()
        for old, new, message in (
            ('"CC-BY-4.0"', '"All rights reserved"', "is not accepted"),
            ('"https://example.com/sample-content"', '"http://example.com"', "https:// link"),
            ('"Sample author"', "3", "author in entry.toml must be one line"),
            ('"Sample author"', r'"a\nb"', "author in entry.toml must be one line"),
            ("Shows a mod", "long " * 30, "longer than 120"),
            ('"Sample author"', '"  "', "author in entry.toml is blank"),
            ('"Shows a mod that replaces files."', '""', "summary in entry.toml is blank"),
            ('["textures"]', "[]", "changes in entry.toml must be a list of"),
            ('"textures"', '"everything"', "changes in entry.toml must be a list of"),
            ('"0.2.0"', '"new"', "min_cafe in entry.toml must be a version"),
            ("min_cafe", "cafe", "unknown key 'cafe'"),
            ("author =", "author", "entry.toml cannot be read"),
        ):
            with self.subTest(new):
                entry.write_text(good)
                self.edit(entry, old, new)
                self.refuses(message)

    def test_missing_files(self):
        for name in ("mod.toml", "entry.toml"):
            with self.subTest(name):
                (self.content / name).rename(self.root / name)
                self.refuses(f"there is no {name}")
                (self.root / name).rename(self.content / name)
        (self.patch / "patches/patch_sample.asm").unlink()
        self.refuses("rpxrecomp cannot read it: patches/patch_sample.asm: No such file")

    def test_version_must_rise(self):
        base = self.root / "base"
        shutil.copytree(self.mods, base)
        self.accepts("--base", base)
        (self.data / "README.md").write_text("New words.")
        self.refuses("its version must be higher than 2.10.3", "--base", base)
        self.edit(self.data / "mod.toml", "2.10.3", "2.9.4")
        self.refuses("its version must be higher than 2.10.3", "--base", base)
        self.edit(self.data / "mod.toml", "2.9.4", "2.10.4")
        self.accepts("--base", base)
        # What only the catalog reads can change alone, and a mod can be new.
        self.edit(self.content / "entry.toml", "Shows", "Has")
        shutil.rmtree(base / "sample-cemu-patch")
        self.accepts("--base", base)

    def test_native_code(self):
        manifest = self.content / "mod.toml"
        good = manifest.read_text()
        for key, value in (("plugin", "content/ui/Title.txt"), ("code_hooks", "02001000")):
            with self.subTest(key):
                manifest.write_text(good + f'{key} = "{value}"\n')
                self.refuses(f"mod.toml has {key}. The catalog does not take native code")
        manifest.write_text(good)
        file = self.content / "content/file"
        for start in (b"\x7fELF", b"MZ".ljust(60, b"\0") + b"\x40\0\0\0PE\0\0", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"!<arch>\n", b"#!/bin/sh", b"\0asm"):
            with self.subTest(start):
                file.write_bytes(start)
                self.refuses("'content/file' is a program")
        file.write_text("MZ is a label. " * 9)
        self.accepts()
        file.unlink()
        for name in ("a.DLL", "a.so", "a.so.1.2", "a.rpx", "a.bat"):
            with self.subTest(name):
                (self.content / "content" / name).write_text("text")
                self.refuses(f"'content/{name}' is a program")
                (self.content / "content" / name).unlink()

    def test_data_patches_need_programs(self):
        self.edit(self.data / "mod.toml", f'programs = ["{"a" * 64}"]\n', "")
        self.refuses("[data_patches] needs programs")

    def test_links(self):
        outside = self.root / "outside"
        outside.write_text("[mod]\n")
        link = self.content / "content/link"
        for target in (outside, self.root, self.root / "nowhere", self.content / "README.md"):
            with self.subTest(target):
                link.symlink_to(target)
                self.refuses("'content/link' is a link")
                link.unlink()
        (self.mods / "linked").symlink_to(self.content)
        self.refuses("linked: only folders of mods belong here")

    def test_paths_that_leave_the_folder(self):
        self.edit(self.patch / "mod.toml", "patches/patch", "../patch")
        self.refuses('invalid mod path "../patch_sample.asm"')

    def test_names(self):
        for name in ("..\\evil", "a:b", "nul.txt", "Con", "end.", "line\nbreak", "what?"):
            with self.subTest(name):
                file = self.content / "content" / name
                file.write_text("text")
                self.refuses("is not a name that every system can store")
                file.unlink()

    def test_names_that_differ_in_case(self):
        (self.content / "content/UI").mkdir()
        self.refuses("'content/UI' and 'content/ui' differ only in case")
        (self.content / "content/UI").rmdir()
        (self.content / "content/ui/title.txt").write_text("text")
        self.refuses("differ only in case")

    def test_unused_files(self):
        for name in ("notes.txt", "patches/old.asm", "mod.toml.previous", ".git"):
            with self.subTest(name):
                (self.patch / name).write_text("text")
                self.refuses(f"nothing uses '{name}'")
                (self.patch / name).unlink()
        # Cafe keeps the old manifest under this name, so a mod cannot use it for a patch.
        before = "patches/patch_sample.asm"
        for name in ("mod.toml.previous", "Mod.toml.PREVIOUS"):
            with self.subTest(name):
                (self.patch / before).rename(self.patch / name)
                self.edit(self.patch / "mod.toml", before, name)
                self.refuses(f"nothing uses '{name}'")
                before = name

    def test_stray_file(self):
        (self.mods / "notes.txt").write_text("text")
        self.refuses("notes.txt: only folders of mods belong here")

    def test_limits(self):
        used = sum(file.stat().st_size for file in self.content.rglob("*") if file.is_file())
        used -= (self.content / "entry.toml").stat().st_size
        big = self.content / "content/big"
        with big.open("wb") as file:
            file.truncate(100_000_000 - used)
        self.accepts()
        with big.open("wb") as file:
            file.truncate(100_000_001 - used)
        self.refuses("its files take 100000001 bytes")
        big.unlink()
        for n in range(1_997):
            (self.content / f"content/{n}").touch()
        self.accepts()
        (self.content / "content/more").touch()
        self.refuses("it has 2001 files")

    def test_index(self):
        first, second = self.root / "first.json", self.root / "second.json"
        self.assertEqual(self.run_tool("build", first, "--commit", COMMIT).returncode, 0)
        # The same mods, made in another order.
        shutil.move(self.mods, self.root / "moved")
        for mod in ("sample-data-patch", "sample-content", "sample-cemu-patch"):
            shutil.copytree(self.root / "moved" / mod, self.mods / mod)
        self.assertEqual(self.run_tool("build", second, "--commit", COMMIT).returncode, 0)
        self.assertEqual(first.read_bytes(), second.read_bytes())

        index = json.loads(first.read_text())
        self.assertEqual((index["format"], index["commit"]), (1, COMMIT))
        self.assertEqual([mod["id"] for mod in index["mods"]], [self.patch.name, self.content.name, self.data.name])
        for mod in index["mods"]:
            folder = self.mods / mod["id"]
            files = {str(file.relative_to(folder)): file.read_bytes() for file in folder.rglob("*") if file.is_file()}
            del files["entry.toml"]
            expected = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()}
            self.assertEqual({file["path"]: (file["size"], file["sha256"]) for file in mod["files"]}, expected)
        content = index["mods"][1]
        del content["files"]
        self.assertEqual(content, {
            "id": "sample-content", "name": "Sample content", "version": "0.1.0",
            "title_ids": ["0005000012340000"], "programs": [], "author": "Sample author", "license": "CC-BY-4.0",
            "source": "https://example.com/sample-content", "summary": "Shows a mod that replaces files.",
            "changes": ["textures"], "min_cafe": "0.2.0",
        })  # fmt: skip
        self.assertEqual(index["mods"][2]["programs"], ["a" * 64])

    def test_no_index_for_bad_mods(self):
        (self.content / "notes.txt").write_text("text")
        self.assertEqual(self.run_tool("build", self.root / "index.json", "--commit", COMMIT).returncode, 1)
        self.assertFalse((self.root / "index.json").exists())


if __name__ == "__main__":
    unittest.main()
