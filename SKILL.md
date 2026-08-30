---
name: vlog-timeline-qa
description: Audit creator-led long-form vlog timelines using structural metadata plus required watching and listening. Use when a user asks to review, diagnose, or quality-check a CapCut vlog without changing it. Do not use for autonomous metadata-only conclusions, editing, export, publishing, or unrelated video formats.
---

# Vlog timeline QA

Help an editor inspect a creator-led vlog without changing it. Structural automation may expose repetitive quality checks; it must not pretend that project metadata understands speech, humour, emotion, privacy, or taste.

## Keep the task read-only

- **Structural audit:** inspect timeline metadata and report evidence such as gaps, overlaps, audio-state proxies, cue clusters, and unresolved material references.
- **Playback QA:** watch and listen at normal speed, then report timestamped story, speech, privacy, music, graphics, or continuity issues.
- **Reference comparison:** study a completed human edit and distinguish observations from possible reasons and reusable hypotheses.

Navigation, playback, and inspection do not grant permission to edit, buy media, change accounts, delete sources, export, or publish. If the user wants issues fixed, complete the authorized review and ask for a separate editing task.

## Use structural evidence carefully

The bundled audit helper reads a CapCut-like `draft_info.json` and reports timeline structure without altering the project:

```bash
python3 scripts/audit_timeline.py /path/to/draft_info.json --pretty
```

Treat its labels as proxies. A muted clip is not automatically B-roll; a live clip is not automatically dialogue; a gap is not automatically an error. Never make a story, speech, privacy, music, or emotional-impact decision from JSON, waveforms, transcripts, or thumbnails alone.

Reports are identifier-minimised by default: do not add project paths, creator names, material filenames, IDs, transcript text, or client metadata. Timing, track counts, and issue patterns may still be confidential, so keep reports local unless the user approves sharing. Use only synthetic data in documentation and public bug reports.

## Work in editorial passes

For playback QA, read [the editorial workflow](references/editorial-workflow.md) to understand the stages being checked. Watch the complete story before judging isolated clips, and separate observed problems from suggested remedies.

When suggesting a remedy, preserve the editability of source picture, native audio, music, effects, titles, and overlays. Do not modify or flatten the timeline during an audit.

For any work involving real creator media, reports, client assets, or publication, read [privacy and permissions](references/privacy-and-permissions.md).

## Human review gates

Before calling a full audit complete:

- watch the full sequence at normal speed;
- audition every suspected dialogue, ambience, and music boundary with context on both sides;
- confirm that no speech is clipped, accidentally muted, or masked;
- flag private off-camera conversation that appears to lack a story purpose; do not remove or mute it during an audit;
- check titles, sponsor language, graphics, first and last frames, gaps, missing media, and abrupt level changes;
- state clearly when audio monitoring, source access, or playback was unavailable; in that case report “structural pass complete; playback QA incomplete” rather than calling the full audit complete.

Report what was inspected, the evidence for each issue, what remains a human decision, and any unresolved risk. Never imply that a change, export, or upload happened.
