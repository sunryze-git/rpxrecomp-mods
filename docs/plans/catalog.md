# Mod catalog

Status: approved by the user on 2026-12-25. Local work and commits only. Creating the public repository, pushing
anything and publishing a mod are separate questions.

## Goal

A repository of mods for rpxrecomp that people add to by pull request, and an index that Cafe can read.
Second of three scopes for rpxrecomp #53: identity (done), this catalog, then Browse in Cafe.

## Decisions so far (user, 2026-12-24 and 25)

- A separate repository. Every mod comes in by a pull request that the user approves.
- No native plugins at launch.
- Single Cemu packs only if their license allows it. No mirroring of Cemu's collection.
- Cemu presets are the scope after the catalog.

## Layout

    mods/<id>/mod.toml      what Cafe installs, with the files it names
    mods/<id>/entry.toml    for the catalog: author, license, source, one-line summary, what it changes
    mods/<id>/...           patches and content
    tools/catalog.py        check and build, Python standard library only
    tests/                  invented mods, good and bad
    CONTRIBUTING.md         rules and how to submit

The build writes `index.json`: a format number, and for each mod its ID, name, version, title IDs, programs,
what it changes, author, license, source, smallest Cafe version if it needs one, and each file with its path,
size and SHA-256.

## Choices

1. **Cafe downloads the listed files one by one, not an archive.** Cafe has no archive reader, and this avoids
   writing one that must resist hostile archives. The cost is slow installs for packs with thousands of files.
   An archive can be added to the index later.
2. **One reader of `mod.toml`.** The checker asks `rpxrecomp` how it reads a manifest instead of having a third
   parser that could disagree. This needs a small command in the main repository, such as
   `rpxrecomp mod <folder>`, as its own PR.
3. **Only the newest version is offered.** Older ones stay in the history.
4. **The tools are GPL-2.0-or-later, like rpxrecomp.** Each mod names its own license.

## What the checker refuses

- A folder name that is not the mod's `id`, or a missing `id`, `version`, title ID, author, license, source
  or summary.
- A changed mod whose version is not higher than before.
- `plugin` or `code_hooks`, which only plugins use, and executables or libraries of any system.
- Data patches without `programs`. Cemu patches carry their own checksum of the game.
- Links, paths that leave the folder, names that differ only in case, files that nothing uses, and mods over
  a size limit of 100 MB and 2,000 files. Big texture packs may not fit.
- A license outside a short list that allows sharing.

It cannot tell whether a replacement file or patch contains Nintendo data. Reviewers check that by hand, and
the pull request form asks where each content file came from.

## Done criteria

1. `tools/catalog.py check` accepts the good sample mods and refuses each bad one with a message that says what
   to fix. The tests hold one sample for every rule above.
2. `tools/catalog.py build` writes the same `index.json` for the same input, and every listed size and hash
   matches the file.
3. The good samples import into Cafe's mod store. A test runs `ModStore::importMod` on them.
4. The checks run in GitHub Actions form, tried locally with the same commands. Not run on GitHub until the
   repository is public.
5. A person who follows CONTRIBUTING.md can make a valid entry without help. **Manual (user).**

## Chunks

- [x] In rpxrecomp: `rpxrecomp mod <folder>` prints how a manifest is read, with a test (branch `feat/mod-info`, local)
- [x] Checker, samples and tests
- [x] Index
- [x] Contributor rules, pull request form and workflow file
- [x] Independent review (GPT-6.3 Astra, 2026-12-25). It found three blocking problems, fixed with tests: a patch named
      `mod.toml.previous`, which Cafe removes; decimal numbers that rpxrecomp and Cafe read differently, fixed in
      rpxrecomp; and blank text in `entry.toml`. The fixes had no second review.

## Details settled while building

- "What it changes" is a short list of fixed words, so that Browse can filter by them.
- A change to `entry.toml` alone needs no higher version, because Cafe does not install that file.
- `README.md` and `LICENSE` are allowed beside the mod's own files.
- Names that Windows cannot store are refused.
- The licenses leave out the non-commercial ones (CC BY-NC). Texture packs often use them, so this may come up.

- The workflow does not run the import test, because that needs a Qt build of Cafe. Run it locally with
  `MODSTORE_TEST` set to rpxrecomp's `modstore_test`.
- The workflow uses rpxrecomp's `main`, so `rpxrecomp mod` has to be merged there before the catalog is published.

## Friction

- `mod.toml` looks like TOML but is not: `10001000 = "f32:1.5"` is refused, and only the form without quotes works.
- The PR watch reported passing checks of the old head right after a force-push.

## Later

- Native plugins: source in the open, built by the catalog's CI from a reviewed commit, one build for each
  system and CPU, the plugin ABI in the index.
- Large packs as archives.
- Signing the index, so that a taken-over host cannot offer other files.
- Screenshots, dependencies between mods, more than one catalog.
