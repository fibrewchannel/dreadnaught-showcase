# Dreadnaught Showcase

Dreadnaught Showcase is a public-safe version of Dreadnaught: a prompt-engineering and prompt-export engine for Draw Things-style image workflows.

It is designed to show the core ideas clearly:
- structured prompt templates instead of one-off text blobs
- reusable variable lists and prompt sets
- model-aware prompt assembly
- prompt-file export for downstream workflows
- a local web UI for browsing, editing, and testing prompt libraries

## What This Repo Is
This is a curated showcase build.
It includes:
- the core engine
- the web UI
- a small public-safe sample prompt library
- sample model configs
- prompt export support

## What This Repo Is Not
It is not the full private working archive.
It does not include:
- personal prompt corpora
- local databases or state files
- private output artifacts
- historical backups and experimental branches

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run_webui.py
```

Then open:
- `http://127.0.0.1:5001`

## CLI Examples

```bash
python refactored_main.py --dry-run
python refactored_main.py --export-prompts --export-format prompt-file
python refactored_main.py --all-prompts --export-format prompt-file
python refactored_main.py --all-prompts --export-format prompt-file --no-sweep
```

## Showcase Structure

- `refactored_main.py` - CLI entry point
- `run_webui.py` - local web UI launcher
- `core/` - prompt, config, model, and generation logic
- `utils/` - helpers for prompt export and seed generation
- `rsrc/` - sample prompt, variable, and model data
- `webui/` - Flask UI
- `scripts/dt_render_seeds.js` - Draw Things seed renderer
- `docs/CONTROL_FLOW.md` - architecture notes

## Public-Safe Defaults
- prompt export file writes into `output/`
- sample prompts are SFW and generic
- no local DB or state is required to browse the sample library
- the app falls back to `rsrc/go_prompts.py` if no database is present
- image outputs, rejects, and prompt exports stay inside the repo's `output/` tree

## Included Showcase Prompts
- `storm_glass_observatory`
- `library_of_embers`
- `signal_in_the_marsh`
- `cathedral_machine`
- `midnight_bus_terminal`

These are intentionally small, readable examples meant to show the structure of the system rather than the full private prompt corpus.

## Why This Exists
The goal is to show Dreadnaught as a reusable prompt-systems tool rather than a pile of private prompt history. The interesting part is the engine: structured prompts, variable resolution, model-aware assembly, and export workflows.

## Notes
- The sample prompt library is intentionally small and generic.
- Seed rendering support is included, but you will still need your own Draw Things setup if you want live generation.
- Private prompt corpora, local databases, and personal assets are intentionally excluded from this repo.

## License
This repository is released under the MIT License. See [LICENSE](LICENSE).
