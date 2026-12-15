# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current state

The repository has no application code yet and no commits. It contains only a Python virtual environment.

- `bulk/` is a Python **3.15** venv (created from `C:\Python315\python.exe`) with only pip installed. Its own `.gitignore` (`*`) keeps it out of git, so don't put project source inside `bulk/`.
- There is no dependency manifest, test setup, linter config or README yet. When you add them, update this file with the real build, lint and test commands.

## Environment

The platform is Windows. Activate the venv before installing or running anything:

```powershell
.\bulk\Scripts\Activate.ps1      # PowerShell
```
```bash
source bulk/Scripts/activate     # Git Bash
```

Or call the interpreter directly without activating it: `bulk/Scripts/python.exe`.
