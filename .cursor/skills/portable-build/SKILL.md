---
name: portable-build
description: Maintain the portable Strata fork, sync upstream/main by merge or rebase, rebuild existing outputs with REBUILD.bat, and verify CONFIG, CLEAN, profile-configuration, WebUI and runtime isolation.
---

# Portable build and upstream sync

Read [modules.md](modules.md) for patch sites and [the portable spec](../../../docs/PORTABLE.md)
for behavior. Record the verified upstream version and commit **only** in the
[portable cover](../../../README.md#official-alignment). A source sync does not rebuild a user's engines.

## Boundaries for every change

- Take upstream model code, build rules, tokenizer, prepare tools and inference fixes together.
  Check new flags and model formats against the actual build target, not just the release notes.
- Keep `app/` and `terminal/serve/web/` identical to the target in git. Never build, stage or
  start those UIs for portable. Use `profile-configuration/web` and `portable_host.py`.
  Chat loads the copied Python service on loopback with `--offline`. Per-model bats run
  the engine's `--serve` protocol directly. Do not put `--serve` in JSON `args`.
- Keep official defaults with `STRATA_PORTABLE_ROOT` unset. Respect explicit path overrides.
  Otherwise keep runtime writes under the chosen output outside the checkout. Models and
  mmproj are read-only. No sibling `pack/`, AppData or user cache writes. Honor explicit
  tool workspace limits. Only ignored CONFIG settings, logs, profiles and BUILD bats belong in git's worktree.
- Only explicit CONFIG/build preparation may install Python dependencies. No automatic
  downloads, updates, feeds, remote images or MCP at runtime, including Models → Add.
  Keep local tools, user-clicked links and optional LAN; default to loopback.
- For a local edit, change only the relevant module, update the spec and
  [patch inventory](../../../docs/PORTABLE_CHANGES.md) as needed, then run the affected checks below.

## Rebuild an existing output (separate permission)

1. A merge, rebase or push never implies deployment. Only update an existing output when
   the user requests it. For a rebuild change, run the portable tests below in temporary
   folders first. Never edit generated model profiles to make the tests pass.
2. Run `REBUILD.bat --plan` from the checkout. Use `--output "PATH"` consistently if
   overriding CONFIG. Check the actual path, cores, architecture, version and dependency
   action. Stop on conflicting stamps, unexpected targets or busy processes. Never kill
   a user's process or run old BUILD scripts to update a live workspace.
3. With approval run `REBUILD.bat --yes`. Verify the logs, probes, isolated loopback
   health and unchanged settings digests. Report the backup and Start paths. Do not
   load a real model or claim inference parity from a version or health check.
4. An interrupted deployment takes priority on the next run. Keep `.rebuild` intact.
   For an explicitly requested undo use `REBUILD.bat --rollback` with the same output.
   See [upgrade steps](../../../docs/PORTABLE.md#upgrade-an-existing-output).

## Before a sync

1. Start on `portable`. Check `git status -sb`, `git remote -v`, `git remote get-url --push origin`
   and `git ls-remote origin refs/heads/portable`. Stop for unrelated changes or unexpected
   branch movement. Never stash, reset or rewrite the user's work. Record the local and remote tips.
   `origin` must be the user's fork (`mirabarukaso/Strata`); `upstream` must be `Niko1221/Strata`.
2. Fetch `git fetch --no-tags upstream main`. Pin the requested full commit as `TARGET`
   (default `git rev-parse upstream/main`); verify `git merge-base --is-ancestor TARGET upstream/main`.
   Use the recorded SHA everywhere below. Do not move either `main` or use `origin/main`.
3. Record `START` = `git rev-parse portable` after any approved skill-only commit.
   `git merge-base --all START TARGET` should give one `BASE` matching the previous alignment.
   Investigate unexpected ancestry; if `BASE` equals `TARGET` there is nothing to merge.
   Compare `git diff --name-status -M BASE START` with `git diff --name-status -M BASE TARGET`.
   Review both sides of renames and deletions. Do not rely on a truncated web comparison.
4. Inspect overlaps **and new entry points** in engine CMake/CLI, serve, control, tokenizer,
   dependencies, cache/session paths, downloads and UI assets. Trace any new writes or requests
   reachable from the portable hosts even if Git reports no conflict.

## Integrate on a temporary local branch

Use `git switch -c sync-<short-sha> START` with a fresh name. Substitute the recorded
commit IDs for `START`, `BASE`, `TARGET`; these are placeholders, not branch names.

- **Published portable (default):** `git merge --no-ff --no-commit TARGET`. Resolve,
  stage named files, run acceptance checks, then commit with both parents intact.
- **Unpublished linear work only:** confirm `git rev-list --merges BASE..START` is empty
  and none of the commits to replay are published. Use `git rebase --onto TARGET BASE`.
  Resolve each stop, stage named files, `git rebase --continue`. Compare
  `git range-diff BASE..START TARGET..HEAD` and verify no portable behavior was dropped.
  Never rebase a published portable branch just to keep a straight history.
- **Conflicts:** list `git diff --name-only --diff-filter=U`. Compare explicit snapshots
  (`git show TARGET:path`, `git show START:path`, and `REBASE_HEAD` for the current replay).
  Never apply blanket ours/theirs. Keep upstream features, replay only portable hooks.
  Keep the portable cover; copy `TARGET:README.md` byte-for-byte to `README.official.md`.
  Keep `START-HERE.bat`, `UPDATE.bat` and `PORTABLE-*.bat` absent. See [modules.md](modules.md).
- **Clean merges still need review.** Check the staging diff against `TARGET` for each
  overlap. A version or provider label may have changed without updating the upstream
  tests. Update the alignment in `README.md` before running version checks. Preserve
  the `` `main` **X.Y.Z** / engine **A.B.C** `` line that the version test cross-checks.
- **Stop** if a new model requires incompatible launch semantics, an ambiguous path rewrite
  changes precedence, or a feature needs external access. Report the affected paths and
  decision. To abandon an active operation use `git merge --abort` or `git rebase --abort`
  as appropriate. After a completed operation, keep the temporary branch for diagnosis
  and return to `portable` when clean. Never discard edits or touch an existing output.

## Acceptance and publication

From `terminal/`, run:

```sh
python -m pytest tests/terminal/test_portable_paths.py tests/terminal/test_portable_make_run.py tests/terminal/test_portable_chat.py tests/terminal/test_state_paths.py tests/terminal/test_portable_rebuild.py
python -m pytest tests/terminal/test_tui2_023_versions.py tests/terminal/test_install_scripts_env.py tests/terminal/test_net_install_sh.py tests/terminal/test_inkling_lineup.py tests/terminal/test_troubleshooting_page.py tests/terminal/test_packaging_pins.py tests/terminal/test_update_bat_stub.py tools/test_cyrillic_paths.py
```

If `tests.terminal` is shadowed by a user-installed `tests` package, confirm its location
with `python -c "import tests; print(tests.__path__)"`. From `terminal/`, replace
`python -m pytest` with `python -s -c "import tests,site; site.addsitedir(site.getusersitepackages()); import tests.terminal, pytest; raise SystemExit(pytest.main())"`
for that process only. Do not edit the user's Python installation.

Run relevant tokenizer and serve cases for changed interfaces, for example:

```sh
python -m pytest tools/test_strata_tokenizer.py tools/test_tokenizer_plain_spans.py tools/test_qwen4_split_gguf.py serve/test_nemochonk_tokenizer.py tools/test_inkling_tokenizer.py tools/test_hy4_tokenizer.py serve/test_muse_kind.py serve/test_nemochonk_kind.py serve/test_qwen4_kind.py serve/test_hy4_kind_unified_plan.py serve/test_vision_workdir.py serve/test_server.py::VisionTempFiles
```

Use temporary outputs. The staging test exercises an actual uv install if available;
no model downloads. For fork sync skip the full `python tools/check`, desktop and long
hardware checks unless requested. Report skips and untested builds; never infer GPU parity.

From the repo root, update the cover, spec and patch inventory. Require no unmerged entries,
no unstaged changes, and review `git diff --cached --name-status TARGET`.
Verify `git diff --cached --exit-code TARGET -- engine app terminal/serve/web`
and compare `git rev-parse :README.official.md` with `git rev-parse TARGET:README.md`.
Only after the blobs match, run `git diff --cached --check TARGET -- . ':(exclude)README.official.md'`
so upstream whitespace in the exact copy is not rewritten.
After committing, verify `TARGET` is an ancestor, `git diff TARGET HEAD` contains only
portable changes and `git status -sb` is clean.

For merge, `git switch portable` then `git merge --ff-only sync-<short-sha>` after checking
`portable` still points at `START`. For an approved unpublished rebase, keep a backup ref
at `START` and update the unpublished branch from the temporary branch with
`git update-ref refs/heads/portable HEAD START` only if it is not checked out elsewhere.
Switch back to `portable`. Only when asked to publish, recheck the push URL and remote tip,
verify any remote tip is an ancestor of the result, then `git push origin portable:portable`.
Read back the SHA with `git ls-remote origin refs/heads/portable`. On failure or divergence
stop. No force push, upstream write, `main` push or official PR.
