# Adding a mod

## What is accepted

- Mods that you made, or whose license lets you share them. Say where the mod comes from.
- Code patches in Cemu's format, data patches, and replacement files that contain nothing of the game.
- No native code: no plugins, `code_hooks`, programs, libraries or scripts. This may change later.
- Nothing taken from a game or a console: no original or edited textures, models, sound, text or programs, and no keys.
- At most 100 MB and 2,000 files for each mod.

## Make the folder

Choose an ID of 1 to 64 lowercase letters, digits and hyphens, not starting with a hyphen. It names the folder and never changes.

    mods/better-hud/
      mod.toml          what rpxrecomp reads
      entry.toml        what the catalog shows
      patches/hud.asm   patch files that mod.toml names
      content/...       replacement files, at their path in the game's content folder
      README.md         optional
      LICENSE           optional, the license's text

`mod.toml`:

    [mod]
    id = "better-hud"
    version = "1.0.0"
    name = "Better HUD"
    title_ids = ["0005000012340000"]
    patches = ["patches/hud.asm"]

- `version` is three numbers of at most nine digits, without leading zeros. Raise it with every change to the mod's files, except `entry.toml`.
- `title_ids` lists each region of the game that the mod works with.
- `programs` lists the SHA-256 of each `.rpx` the mod is made for. A mod with `[data_patches]` needs it.
  `sha256sum path/to/game.rpx` prints it.
- A patch file names its game version in `moduleMatches`. `rpxrecomp checksum path/to/game.rpx` prints the value.

Leave out `patches` if the mod has none. Values in `[data_patches]` with a type have no quotes:

    [data_patches]
    10001000 = f32:1.5

`entry.toml`:

    author = "Your name or nickname"
    license = "MIT"
    source = "https://example.com/better-hud"
    summary = "Moves the health bar out of the way."
    changes = ["hud"]

- `license` is one of the names listed in `tools/catalog.py` under `LICENSES`.
- `source` is a page where people can see where the mod comes from, such as its repository or forum post.
- `summary` is one line of at most 120 characters.
- `changes` lists one or more of: `controls`, `fixes`, `frame-rate`, `gameplay`, `graphics`, `hud`, `sound`, `text`,
  `textures`.
- `min_cafe = "1.2.0"` is optional. Add it if the mod needs that version of Cafe or a newer one.

## Check it

You need Python 3.11 or newer and the `rpxrecomp` program.

    python3 tools/catalog.py check --rpxrecomp path/to/rpxrecomp

It says what to fix. For an update, also compare with the published mods to see whether the version must rise:

    git fetch https://github.com/sunryze-git/rpxrecomp-mods main
    git worktree add .worktrees/published FETCH_HEAD
    python3 tools/catalog.py check --base .worktrees/published/mods --rpxrecomp path/to/rpxrecomp
    git worktree remove .worktrees/published

Then import the folder on Cafe's Mods page and play the game with it.

## Open a pull request

Put one mod in each pull request and fill in the form. The same check runs there. `main` only takes pull requests that
passed it, on a branch that has the newest `main`, so update yours if another mod was added first. The check cannot tell whether a file came
from a game, so a person reads the mod too, and may ask how a file was made.
