---
name: java-format
description: Lint Java and MyBatis XML, review IDEA findings, or preview and apply Java formatting.
---

# Review the current changes

Run [check_java_format.py](scripts/check_java_format.py) with `--help` for scope and options. Pass `--no-idea` on untrusted projects. Preserve partial staging.

Before removing apparently unused code, check framework bindings, dynamic JSON keys and external callers. Verify standalone MyBatis result maps against the schema when no prior mapping or owning mapper exists.

## Format with IDEA

Show the full preview diff, including changes outside edited lines, and confirm scope before applying. If the project formatter differs or the preview is unavailable, get the diff from IDEA. Review proposed `//` markers separately from logic changes and preserve explanatory comments.

Clear the selection and run **Reformat Code** on the **whole file** unless explicitly asked for a narrower scope. Apply confirmed spacing fixes and rerun the preview.
