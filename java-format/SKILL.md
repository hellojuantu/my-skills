---
name: java-format
description: Review changed Java and MyBatis mapper XML in a Git repository using Juantu's style checks and the project's formatter profile. Use for format requests, Java editing, and confirmed IDEA Reformat Code passes.
---

# Review Java and MyBatis changes

Resolve [scripts/check_java_format.py](scripts/check_java_format.py) beside this skill. From the Java Git repository, run `python3` with the checker's absolute path. The checker requires JDK 17 or later.

## Review the current changes

The default checks the working tree. Use `--base REF` for committed changes and `--head REF` to select their tip. The formatter preview uses the repository's IDEA Eclipse Formatter settings or `codeformat.xml`, then the parent workspace's IDEA settings. The other checks also run when the preview is unavailable.

Treat a standalone `format` request as read-only and post the file list and findings in chat. Before running IDEA **Reformat Code** or a separate formatting pass, show files, selections and the proposed diff. Apply the confirmed scope.

## Reading the findings

The Java parser checks changed method and constructor arguments for mixed line breaks and complex arithmetic. Keep arguments together or put one per line. For explicit `( //` calls, keep the existing end markers. Name calculated values before the call.

Keep simple ternaries on one line. Separate nested choices and compound boolean conditions. When a local method has several literal boolean flags, use names that describe each choice. The checker skips overloaded method names and external receivers. It parses source without resolving project dependencies.

Run `python3 -m unittest discover -s java-format/tests` from the skills repository to check both working tree and committed diffs.
