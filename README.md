# Mods for rpxrecomp

A catalog of mods for games that run with [rpxrecomp](https://github.com/sunryze-git/rpxrecomp).
Each mod is a folder in `mods/`. Mods are added by pull request, and a person reads each one before it is accepted.

To add or update a mod, read [CONTRIBUTING.md](CONTRIBUTING.md).

This repository holds no games and no Nintendo files. Each mod has its own license, named in its `entry.toml`.
The tools are under the [GPL-2.0-or-later](LICENSE).

## The index

`python3 tools/catalog.py build index.json --commit <hash>` checks every mod and writes a list of them for programs to
read. It has a `format` number, the `commit` whose files it describes, and `mods`. Each mod has what its `mod.toml` and `entry.toml` say, and its `files`: the path in the
mod's folder, the size in bytes and the SHA-256. `entry.toml` is not among the files, because it is not installed.
