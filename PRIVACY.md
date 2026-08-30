# Privacy statement

This repository contains no client footage, creator identity, transcripts, campaign assets, licensed music, private conversation, or reports from a real editing project. The example timeline is hand-built synthetic data.

The audit helper reads a local timeline file and writes nothing to the source project. Its default report intentionally excludes the input path, project name, material filenames, internal IDs, and text content. This makes the output identifier-minimised, not anonymous: exact timings, track counts, cue patterns and detected issues may still be confidential or fingerprint a project. Keep real reports local, delete them when no longer needed, and share them only with approval.

Structural signals such as muted audio or a timeline gap are evidence for human review, not conclusions about story or quality.

Do not attach a real `draft_info.json` to a public issue. Reproduce problems with a minimal synthetic fixture instead.

This is an independent, unofficial workflow and is not affiliated with or endorsed by CapCut or ByteDance.
