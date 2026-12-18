---
name: Add a New Router Model
description: Enable a new ASUS router model in the 3004 AsusWrt-Merlin.ng line, including target.mak, SDK tree files, WWW assets, CI, copy-prebuilt support, model-specific prebuilts, and build verification.
---

# Add a New Router Model

Use this skill when asked to enable a new router model in the 3004 line, for
example `RT-AX58U_V2`, from an extracted ASUS GPL tree. It covers target
configuration, SDK tree files, WWW assets, CI, prebuilt copying, ignored
binaries, committing, and CI iteration.

## Inputs to establish first

1. **Model and build name**: the `BUILD_NAME` from the GPL's
   `release/src-rt/target.mak`, for example `RT-AX58U_V2`.
2. **SDK directory**: for example `src-rt-5.04axhnd.675x` or
   `src-rt-5.02axhnd.675x`.
3. **Profile**: the `PROFILE="..."` value on the model's base target, for
   example `96756GW`.
4. **GPL root**: the extracted ASUS GPL source tree.
5. **Repository root**: this 3004 checkout of
   `Asuswrt-Merlin/asuswrt-merlin.ng-3004.gnuton`.
6. **Current branch**: usually a model-specific branch such as
   `3004.388.x_<MODEL>`.

Check that `make <lowercase-model>` maps to `BUILD_NAME=<UPPERCASE-MODEL>`.
`release/src-rt/Makefile` derives it from `MAKECMDGOALS`.

## 1. Add the target to target.mak

Extract the exact model block from the GPL, including its base definition if
that base is missing from the repo.

```bash
grep -n '^export <MODEL>' "$GPL/release/src-rt/target.mak"
grep -n '^export HND-' release/src-rt/target.mak
grep -n '^export <MODEL>' release/src-rt/target.mak
```

Copy the full block verbatim. Do not invent or trim flags unless the repo needs
a model-specific override that already exists for sibling models.

## 2. Add the target profile file

The build uses:

```text
release/src-rt-<sdk>/targets/<PROFILE>/<PROFILE>.<BUILD_NAME>
```

Example:

```text
release/src-rt-5.04axhnd.675x/targets/96756GW/96756GW.RT-AX58U_V2
```

Copy the GPL target file when it is missing. Also check
`release/src-rt/Makefile` for model-specific branches that set DTS selection,
image naming, or LED and switch handling.

## 3. Update the SDK tree

Copy and track the model's SDK source and prebuilt files. The build copies
`router-sysdep.<model>` into `router-sysdep` and selects bootloader objects
from the model directory.

Confirm these paths exist after the import:

```text
release/src-rt-<sdk>/router-sysdep.<model-lowercase>/
release/src-rt-<sdk>/bootloaders/obj.<model-lowercase>/
release/src-rt-<sdk>/targets/<PROFILE>/<PROFILE>.<BUILD_NAME>
```

- Copy the full GPL `router-sysdep/` tree with the same excludes as
  `tools/copy-prebuilt` (for example `stress/Makefile` and `wlc_types.h`). Do
  not limit the copy to `*/prebuilt/`.
- Copy model-specific bootloader objects, `hostTools/prebuilt/<MODEL>/`,
  kernel and driver prebuilts, and `bcmdrivers` or dongle `sysdeps/<MODEL>`
  files.
- Copy model-specific DTS files under `release/src-rt-<sdk>/kernel/dts/` when
  the GPL provides them.
- Add the model to every relevant branch and preflight `mkdir -p` list in
  `tools/copy-prebuilt` before running it. Check that the script covers the
  model's SDK branch, `router-sysdep` rsync, `bootloaders/obj` copy, host tools,
  and model-specific prebuilts.
- Check `release/src-rt-<sdk>/Makefile` and `release/src-rt/Makefile` for model
  branches that set DTS selection, image naming, or LED and switch handling.
- Run the ignored-file check in section 7 and force-add every binary the build
  expects.

## 4. Update the WWW tree

The 3004 `tools/copy-prebuilt` script does not copy the model-specific WWW
tree. Copy it from the GPL and update the shared lists by hand:

```bash
rsync -a "$GPL/release/src/router/www/sysdep/<MODEL>/" \
  release/src/router/www/sysdep/<MODEL>/
```

- Add `<MODEL>` to the relevant model lists and filters in
  `release/src/router/www/Makefile`, including USB, traffic analyzer, UI, and
  language filters that apply.
- Copy other model-specific router assets from the GPL, including
  `release/src/router/rom/apps_scripts/runin/<MODEL>/` and `lltd.arm/` icons.
- Check `based_modelid` conditions in `.asp` and `.js` files when the model
  needs different UI behavior. Take only the model-specific changes from the
  GPL.
- Confirm the copied images, scripts, and assets are tracked. Check
  `git status --porcelain=v1 | grep -i '<MODEL>'` and the ignored-file command
  in section 7.

## 5. Add the model to CI and metadata

Edit the `prepare-job` matrix `entries` array in
`.github/workflows/github-actions.yml`. Use the lowercase model name and the
packaging model name from the GPL.

```yaml
'{"model":"<model-lowercase>","asset":"<MODEL>","sdk":"src-rt-5.04axhnd.675x","ui":"default","skip":false}'
```

Add `tuf` or other UI rows only if the model supports that UI. Also update:

- The `Unknown model` valid-values list in the same workflow.
- The `model:asset` list in the manifest publish job.
- The supported model list in `README.md`.
- The supported model list in `AGENTS.md` if it lists models.

To build only one entry while developing, use the `workflow_dispatch` `model`
input instead of commenting matrix rows out. This repository builds only
`3004.*` tags.

## 6. Add copy-prebuilt support and userland prebuilts

Edit `tools/copy-prebuilt` and add the model to the branch for its SDK. Check
every place that copies model-specific files:

1. SDK branch condition and `SDK` / `ARCH` / `HND` variables.
2. `router-sysdep.<model-lowercase>` rsync.
3. `bootloaders/obj.<model-lowercase>` copy.
4. `hostTools/prebuilt/<MODEL>/` host tools.
5. Model-specific `bcmdrivers`, kernel, and WL prebuilts.
6. `release/src/router/*/prebuild/<MODEL>` and `prebuilt/<MODEL>` directories.
7. Any special handling such as switch objects, U-Boot PHY objects, or
   model-specific bootloader source changes.

Run the script from the GPL root with `REPO` set to this checkout. Review the
log for missing files that the build expects.

## 7. Commit ignored prebuilts

`.gitignore` files exclude `*.so` and some binaries. New model files are often
silently left untracked. Force-add them:

```bash
git ls-files --others --ignored --exclude-standard \
  | grep -iE '<MODEL>|<model-lowercase>' \
  > /tmp/<model>-ignored.txt

xargs -r git add -f < /tmp/<model>-ignored.txt
```

Check for missing `protect_srv`, `libbcm`, `httpd`, `rc`, `shared`,
`lighttpd`, `networkmap`, `nt_center`, `wlc_nt`, and other model prebuilts.

## 8. Handle architecture-specific U-Boot and kernel prebuilts

U-Boot and kernel prebuilts are architecture- and model-specific. Do not
overwrite the shared tree with one model's objects. Use the model-specific
directories:

```text
release/src-rt-<sdk>/bootloaders/obj.<model-lowercase>/
release/src-rt-<sdk>/bootloaders/u-boot-2019.07/prebuilt/<MODEL>/
```

Check the object architecture against the model target. Mixing AArch64 and
ARM32 objects produces `file format not recognized` errors. Copy missing
objects from the exact model GPL and add them to `tools/copy-prebuilt`.

## 9. Commit and push

Keep commits focused, for example:

```text
<MODEL>: add target configuration from GPL <version>
CI: add <MODEL> default build
tools/copy-prebuilt: support <MODEL>
<MODEL>: import SDK and WWW files from GPL <version>
<MODEL>: import prebuilts from GPL <version>
<MODEL>: force-add ignored prebuilt binaries
```

Push the model branch and let CI build it. Before merging, re-enable any CI
rows that were temporarily disabled and run the full matrix once.

## 10. CI iteration

Use `gh` with an explicit repository:

```bash
gh run list -R Asuswrt-Merlin/asuswrt-merlin.ng-3004.gnuton --branch <branch> --limit 5
gh run view -R Asuswrt-Merlin/asuswrt-merlin.ng-3004.gnuton <run-id> --log-failed
```

Fix the first fatal error, commit, push, and repeat. Do not chase known benign
noise unless it is followed by a fatal error.

## Known model-enablement failures

| Symptom | Fix |
| --- | --- |
| `No rule to make target` for a model prebuilt | Copy the missing object from the model GPL and add it to `tools/copy-prebuilt`. |
| `file format not recognized` | Wrong architecture (AArch64 vs ARM32). Copy the object from the exact model GPL. |
| Missing prebuilt in CI | The file is ignored by `.gitignore`; force-add it. |
| Missing WWW page or image | Copy `release/src/router/www/sysdep/<MODEL>/` and check `release/src/router/www/Makefile`. |
| Missing SDK file or Makefile | Copy the full `router-sysdep.<model>` tree and check `bcmdrivers`, `kernel`, and `hostTools` prebuilts. |

## Final verification checklist

- [ ] `target.mak` block matches the GPL
- [ ] target profile file exists
- [ ] `router-sysdep.<model>`, `bootloaders/obj.<model>`, and model-specific SDK files are present and tracked
- [ ] model-specific WWW files are copied and `release/src/router/www/Makefile` lists the model
- [ ] CI matrix, valid-values list, and manifest publish list have the model
- [ ] `copy-prebuilt` handles the model and its SDK
- [ ] complete model-specific U-Boot prebuilts exist
- [ ] ignored prebuilts force-added
- [ ] README and AGENTS model lists updated if needed
- [ ] `git status` clean
- [ ] CI run succeeds
- [ ] temporarily disabled rows restored if they were disabled

## Guardrails

- Do not overwrite shared model-specific objects in place. Use model
  directories and a build-time selector.
- Do not commit unrelated untracked files or editor swap files.
- Do not delete existing model directories with `git clean`.
- Prefer copying from the exact GPL tree the user provided.
- Keep model branches and builds separate when shared binary variants conflict.
