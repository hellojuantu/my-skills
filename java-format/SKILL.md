---
name: java-format
description: Review changed Java and MyBatis mapper XML in a Git repository using Juantu's style checks and the project's formatter profile. Use for format requests, Java editing, and confirmed IDEA Reformat Code passes.
---

# Review Java and MyBatis changes

Resolve [scripts/check_java_format.py](scripts/check_java_format.py) beside this skill. From the Java Git repository, run `python3` with the checker's absolute path. The checker requires JDK 17 or later.

## Review the current changes

The default checks the working tree. Use `--base REF` for committed changes and `--head REF` to select their tip. The formatter preview uses the repository's IDEA Eclipse Formatter settings or `codeformat.xml`, then the parent workspace's IDEA settings. The other checks also run when the preview is unavailable.

Treat a standalone `format` request as read-only and post the file list and findings in chat. Before running IDEA **Reformat Code** or a separate formatting pass, show files, selections and the proposed diff. Apply the confirmed scope.
