---
name: cc-setup
description: After a fork, fill in your own Mini, install Tailscale, and link the CloudCanal skills into Codex. Use for a first CloudCanal install, a new machine, or when ssh cannot reach Mini.
---

# CloudCanal development environment

Fork first. Never commit `mini.env` (`check_repo_invariants.py` blocks it).

## Fill in mini.env

Copy `mini.env.example` in this directory to `mini.env`:

1. Install Tailscale if `tailscale status` is not online (`brew install --cask tailscale` on macOS; `curl -fsSL https://tailscale.com/install.sh | sh` on Linux).
2. Run `tailscale up` and hand the login link to the user (never ask for or type a Tailscale password).
3. Record Mini's MagicDNS name (`MINI_TAILSCALE_NAME`), login user (`MINI_SSH_USER`), and SSH alias (`MINI_SSH_HOST`, usually `mini`) in `mini.env` and `~/.ssh/config` (never use a raw Tailscale IP):

```sshconfig
Host <MINI_SSH_HOST>
  HostName <MINI_TAILSCALE_NAME>
  User <MINI_SSH_USER>
```

4. Run `ssh -o BatchMode=yes <MINI_SSH_HOST> 'hostname -s'` and write the short hostname into `MINI_HOSTNAME`. If SSH prints an identity-check link, continue at [Mini SSH identity check](#mini-ssh-identity-check).

## Mini SSH identity check

`run_mini_test.py` and `slot_claim.py` print Chrome sign-in steps automatically when SSH returns an identity-check link (prefer an already signed-in Google account in Chrome). For direct SSH commands, pass the link to `python3 cloudcanal-dev-test/scripts/ssh_auth.py '<link>'`.

## Link the skills

From the repo root, run `sh cloudcanal-dev-test/skills/cc-setup/scripts/link-skills.sh` to link `pstack`, `cloudcanal-dev-test`, `datasource-lab`, `cloudcanal-console-automation`, `juantu-mode`, and `java-format` into `~/.codex/skills/`. For Cursor, link the desired entry directories individually under its user skills directory. Start a new chat to load them, then follow [Workspace rules](../../references/coding-workflow.md#workspace-rules) and [codex-setup](../../../codex-setup/SKILL.md).
