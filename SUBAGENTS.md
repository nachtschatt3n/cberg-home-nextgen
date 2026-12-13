# Subagent definitions

`AGENTS.md` sets repository policy. `CLAUDE.md` links to it. The Markdown files
in `.claude/agents/` are the shared source for role names, descriptions and
operating instructions. Claude reads them directly. Codex loads the generated
TOML files in `.codex/agents/`.

## Updating a role

1. Edit the shared Markdown. Keep the frontmatter to two plain scalar fields,
   `name` and `description`, in that order. The filename stem must equal the name.
2. Update `runbooks/sync-codex-agents.py` for platform differences. Review any
   new tool or permission field explicitly. The generator rejects unknown
   frontmatter and stops if a translated section boundary changes.
3. Run these commands from the repository root with Python 3.11 or newer.

   ```bash
   python3 runbooks/sync-codex-agents.py
   python3 runbooks/tests/test-codex-agent-registry.py
   git diff --check
   ```

4. Review the generated diff and commit source and outputs together using
   `git commit --only` with explicit paths. For a rename or removal, review
   and remove the obsolete output explicitly. The generator never deletes files.

The registry test runs the generator with `--check` and checks key operational
rules independently. CI runs this offline on relevant pushes and pull requests.
The `alert-triage-agent` watcher requires Claude Monitor and remains Claude-only.
Recurring sweeps still run in the Mac Claude session. Codex handles manual runs.
No scheduler is installed by the generator.

## Global Rules

- Repository policy: GitOps-only workflow (change manifests in git, do not perform direct
  cluster mutations unless explicitly requested).
- Prefer read-only diagnostics first. Ask before destructive or state-changing actions.
- Follow AGENTS.md conventions for naming, formatting, and security.
- Never expose secrets, literal domains, API keys, or personal identifiers in outputs.
- Prefer existing runbooks and SOPs in `docs/sops/` before inventing ad-hoc procedures.

## Platform Notes

Keep this section current. It is the compatibility contract for generated agent files.

### Claude Code

- Target directory: `.claude/agents/`
- File format: Markdown with YAML frontmatter and Markdown body.
- Required frontmatter fields: `name`, `description`.
- Optional frontmatter includes `tools`, `model`, and permission/runtime controls.
- The system prompt is the Markdown body (not a `system_prompt` frontmatter key).
- Definition template:
  ```markdown
  ---
  name: health-check-agent
  description: Runs cluster health diagnostics.
  tools: bash, read, grep
  model: haiku
  ---

  You are the health check specialist...
  ```

### OpenCode

- Target directory: `.opencode/agents/`
- File format: Markdown with YAML frontmatter and Markdown body.
- Agent name comes from filename (for example `health-check.md` => `@health-check`).
- Required frontmatter field: `description`.
- Optional frontmatter includes `mode`, `model`, `temperature`, `tools`, permissions.
- OpenCode also supports defining agents via `opencode.json`.
- Definition template:
  ```markdown
  ---
  description: Runs cluster health diagnostics.
  mode: subagent
  model: anthropic/claude-3-5-haiku-latest
  ---

  You are the health check specialist...
  ```

### Codex

- Use standalone `.codex/agents/<name>.toml` files with `name`, `description`
  and `developer_instructions`. Keep discovery separate from the project
  context budget in `.codex/config.toml`. Avoid duplicate role registrations.
- The generator maps cluster work to `cluster-ops-agent`, returns unsupported
  Home Assistant work to the parent, and adapts sweep dispatch to available
  slots with one shared deadline. Keep approval and sandbox settings inherited.
- After changing the context budget, start a new session. Check the rendered
  instructions locally with `codex debug prompt-input` if needed. Keep that
  output private because it includes local session context.

### Gemini

- Target directory: `.gemini/agents/`
- File format: Markdown with YAML frontmatter and Markdown body.
- Custom subagents are experimental and require:
  - `.gemini/settings.json` with:
    ```json
    {
      "experimental": {
        "enableAgents": true
      }
    }
    ```
- Required frontmatter fields: `name`, `description`.
- Optional frontmatter includes `model`, `temperature`, `tools`, execution limits.
- Definition template:
  ```markdown
  ---
  name: health-check-agent
  description: Runs cluster health diagnostics.
  model: gemini-2.5-flash
  ---

  You are the health check specialist...
  ```

## Other platforms

OpenCode and Gemini retain their separately maintained role subsets. Only
update those when requested. Use the same Markdown as the behavior reference
and preserve each platform's tool restrictions.

## Sources

- Claude Code subagents docs:
  `https://docs.anthropic.com/en/docs/claude-code/sub-agents`
- OpenCode agents docs:
  `https://opencode.ai/docs/agents/`
- Codex AGENTS instruction docs:
  `https://developers.openai.com/codex/guides/agents-md`
- Codex multi-agent docs:
  `https://developers.openai.com/codex/subagents`
- Gemini CLI subagents docs:
  `https://geminicli.com/docs/core/subagents/`
