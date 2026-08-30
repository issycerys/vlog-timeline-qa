# Vlog timeline QA

An identifier-minimised, human-in-the-loop workflow for quality-checking long-form CapCut-like vlog timelines—without pretending that metadata can understand a person’s story.

This repository combines:

- a reusable, read-only Codex skill for structural and playback QA;
- a local, read-only Python helper that surfaces structural timeline evidence; and
- synthetic fixtures and tests that demonstrate the workflow without exposing client media.

It is a portfolio case study and an experimental QA tool, not an autonomous editor. It is unofficial and is not affiliated with or endorsed by CapCut or ByteDance.

## The problem

Long-form vlog editing involves two very different kinds of work:

1. **Editorial judgment:** understanding speech, personality, humour, privacy, emotion and what the audience needs.
2. **Repetitive structural checking:** locating gaps, overlaps, track changes, muted source audio, cue runs and unresolved material references.

The first category should stay human. The second can be made easier to inspect.

```mermaid
flowchart LR
    A[Local timeline metadata] --> B[Read-only structural audit]
    B --> C[Identifier-minimised evidence report]
    C --> D[Editor watches and listens]
    D --> E[Editable decisions in CapCut]
```

## What the public demo does

The audit helper reports structural signals such as:

- track counts and types;
- overall and main-video duration;
- the heuristic and ambiguity state used to select the main video track;
- main-video gaps and overlaps;
- muted, live and unknown source-audio proxy runs;
- groups of audio cues; and
- references to material records that could not be resolved.

Reports are identifier-minimised by default: they omit the input path, project name, material filenames, internal IDs and transcript content. Exact timings, track counts and issue patterns may still reveal confidential information about a project, so real reports should remain local unless sharing is approved.

## What it deliberately does not do

- It does not decide what is dialogue, B-roll, funny, private or emotionally important.
- It does not score story quality or recommend cuts from metadata alone.
- It does not edit or write to CapCut project files.
- It does not flatten a timeline, source music, buy assets, export or publish.
- It does not contain real client footage, creator identity, campaign files or creator-specific style rules.

A muted clip is not automatically B-roll. A live clip is not automatically dialogue. A gap is not automatically a mistake. Every editorial conclusion still requires a person to watch and listen.

The helper currently guesses the main video track by greatest union coverage and reports when the choice is tied. A human should check that selection before relying on its continuity results; a long overlay can otherwise resemble a main track.

## My role

I turned a recurring editing problem into the workflow, requirements, human review gates, confidentiality boundaries and acceptance tests. Codex helped implement the Python helper and test scaffolding; I supplied the editorial domain model, reviewed the outputs against hands-on editing experience and refined the limits on what the tool is allowed to claim.

The public version is rebuilt around synthetic data. It documents the reasoning and collaboration honestly rather than presenting AI-assisted implementation as work I completed alone.

## Try the synthetic demo

Python 3.10 or later is enough; the helper uses only the standard library.

```bash
python3 scripts/audit_timeline.py fixtures/synthetic-vlog/synthetic_draft.json --pretty
```

Run the tests:

```bash
python3 -m unittest discover -s tests -v
```

The helper only reads the supplied JSON. It writes the report to standard output, so a real project is never modified.

## Repository map

```text
.
├── SKILL.md                         Reusable human-in-the-loop workflow
├── agents/openai.yaml               Skill display metadata
├── references/
│   ├── editorial-workflow.md        Style-neutral editing passes
│   └── privacy-and-permissions.md   Boundaries for real creator work
├── scripts/audit_timeline.py        Read-only structural audit helper
├── fixtures/synthetic-vlog/         Hand-built fictional timeline data
├── examples/synthetic_report.json   Checked-in example output
└── tests/                            Behaviour and privacy tests
```

## Design decisions

### Evidence, not false certainty

The report uses narrow labels such as `muted`, `live` and `unknown`. It avoids semantic names that would imply the tool listened to speech or understood the scene.

### Identifier-minimised output

Real editing projects often reveal a creator’s identity through paths and filenames even when no footage is shared. Direct identifying values are excluded from the normal report schema, and the tests guard that boundary. The remaining structural report is still treated as confidential project data.

### Human review at every consequential step

Inspection, editing, exporting and publishing are separate permissions. This public skill is deliberately audit-only and never turns review into permission to change or release work.

### Editability over opaque automation

Native audio, music, effects and titles should remain accessible as independent timeline elements. Automation should help an editor see the work, not hide it behind a rendered master.

## Validation status

The repository validates deterministic structural analysis against synthetic gaps, overlaps, audio-state changes, cue grouping and unresolved references. It does **not** yet claim measured time savings or improved audience performance.

The supported input is deliberately narrow: a hand-built, CapCut-like JSON shape containing top-level `tracks`, `materials` and optional `duration`, with segment `target_timerange` or `render_timerange` values in microseconds. It has not been certified across CapCut versions, operating systems or every project shape. The fixture and tests document the schema that has actually been exercised.

Useful next-stage measures would include:

- precision and recall of issues worth reviewing;
- time spent on setup and final quality assurance;
- false-positive rate across different CapCut project shapes; and
- editor trust after comparing reports with real-time playback.

See [PRIVACY.md](PRIVACY.md) before using the helper with a real project.

## Licence

Code and skill files are available under the [MIT License](LICENSE). Any media used with the workflow remains subject to its own ownership and licence.
