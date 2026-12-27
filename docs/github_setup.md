# Getting the repository onto GitHub and running the Windows CI

The build environment for this delivery has no GitHub credentials and no GitHub integration, so it
cannot create a repository, push, or start a workflow. Nothing below has been run.

## What the workflow does when it runs

File: `.github/workflows/windows-ci.yml`

| Job | Runs on | Triggered by | Produces |
|---|---|---|---|
| tests-windows (matrix) | windows-2022 and windows-2025 | every push to main or master, every pull request, manual run | JUnit XML for the 127 original tests and the desktop tests, smoke log, screenshots |
| e2e-browser | ubuntu-latest | same | browser E2E result, screenshots |
| package-windows | windows-2022 | manual run, or a version tag (`v*`), after tests-windows passes | licence check, PyInstaller one-folder bundle, bundle smoke test, Inno Setup installer, silent install and uninstall test |

These runners are Windows Server images. They are **not** Windows 10 22H2 or Windows 11 client
systems. A green run here is Windows Server evidence only.

## Option A (simplest if you have GitHub on a computer or in a browser with git available)

1. On github.com, create a new **private** repository named `dasos-digitizer`. Do not add a README,
   .gitignore or licence; the project already has them.
2. In a terminal, inside the unzipped project folder (`dasos_stitch_engine`):

       git remote add origin https://github.com/<your-user>/dasos-digitizer.git
       git push -u origin main

   If the project was received as `dasos_stitch_engine.bundle` instead of a folder:

       git clone dasos_stitch_engine.bundle dasos-digitizer
       cd dasos-digitizer
       git remote add origin https://github.com/<your-user>/dasos-digitizer.git
       git push -u origin main

3. Set your own commit identity before pushing if you want your name in the history:

       git config user.name "Your Name"
       git config user.email "you@example.com"
       git commit --amend --reset-author --no-edit

4. Open the repository's **Actions** tab. If GitHub asks, enable workflows. The push in step 2
   starts "Windows CI" automatically.

## Option B (no computer): what is actually possible

- GitHub's web upload accepts individual files and folders, but folders whose names begin with a dot
  (`.github`, `.gitignore`) are often hidden or dropped on phones and tablets. The workflow lives in
  `.github/`, so a phone-only upload normally fails to install the CI.
- A browser-based development environment (for example GitHub Codespaces) provides a terminal, and
  the commands in Option A work there. It needs a GitHub account and a browser that can run it.

## Option C (you provide access; not recommended unless you accept the trade-off)

If you create a fine-grained personal access token limited to the single new repository, with
Contents (read and write) and Actions (read and write), I can push and read run results. The token
would have to be given to me in this conversation, which is the reason this is not the default.
Revoke it when the work is complete.

## Triggering the Windows packaging job by hand

1. Actions tab, choose "Windows CI" in the left column.
2. Choose "Run workflow", select the `main` branch, and run it.
3. The package-windows job starts only after tests-windows passes.

## Reading the results

Each run shows one row per job and matrix entry. Download the artifacts (`results-windows-2022`,
`results-windows-2025`, `DASOS-Digitizer-installer`, `packaging-results`) from the run summary.
