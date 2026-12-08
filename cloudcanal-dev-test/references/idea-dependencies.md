# Sync IDEA dependencies after a version change

Cross-build dependencies between CloudCanal's Gradle projects and Product's Maven project resolve through IDEA's configured Maven Local (`settings.xml` + Gradle `mavenLocal()`). Never point the IDE at a temporary build repository.

1. **Build missing internal artifacts** from a separate checkout at the matching SHA in dependency order: Utils → Parser → License → RDP → Drivers → Schema → CloudCanal. Publish to local repository only; never run `dev_all_build.sh` (it installs local services) and never switch branches of unchanged repos.
2. **Sync verified isolated Maven Local into IDEA's Maven Local** (add `--check` for read-only hash verification):

```sh
python3 scripts/sync_idea_dependencies.py \
  --workspace '<development workspace>' \
  --source '<isolated Maven Local>' \
  --target '<Maven Local IDEA uses>'
```

3. **Verify real resolution** (sync alone does not prove resolution):
   - Gradle projects: `./gradlew -I '<skill directory>/scripts/check_idea_dependencies.gradle' checkIdeaDependencies` (plain `dependencies` can print `FAILED` yet exit 0).
   - Product Maven: compile-check `sidecar` and changed modules with IDEA's `settings.xml`, skipping tests.
   - Reload Gradle and run **Reload All Maven Projects** in IDEA. If Gradle stays red after green resolution with no running task, close and reopen the project.
4. **Inactive profile plugins** (e.g., `output-proguard` needing `proguard-maven-plugin` / `proguard-base`): fetch missing artifacts with `maven-dependency-plugin:get -Dartifact=<g:a:v> -Dtransitive=false` using IDEA's Maven settings. Do not enable or run the release profile.

Local resolution does not publish to the team repo; remote publishing requires explicit authorization.
