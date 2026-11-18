# Digital Hive: Handoff

Use this file to resume after chat history is cleared. The canonical task status is `PLAN.md`; project rules are in `AGENTS.md`; HTTP schemas are in `docs/api-contract.md`.

## Current State

- Integrated branch: `main`; latest integrated stage: 5.1, voice journal assistant (HEAD `ef36c9f`).
- Stage 6.1 implementation is on branch `stage-6.1-rental-listings`, based on `main` at `ef36c9f`; it is not committed or merged. `PLAN.md` correctly remains unchecked for 6.1.
- Stage 6.1 backend, tests, Russian `/rentals` page, navigation/styles, and API contract are implemented. Checks passed: `107 passed` (`.venv\Scripts\python -m pytest apps/api simulator -q`), frontend typecheck, lint, build, and `git diff --check`.
- Latest integrated stage: 5.1, voice journal assistant. Recent integration commits: stage 4.2 `3d3ef6b`, stage 5.1 `ef36c9f`.
- Stages 3.1–3.7, 4.1–4.2 and 5.1 are marked complete in `PLAN.md`.
- Next task: inspect and integrate the completed, uncommitted stage 6.1 branch; after integration the next plan item is 6.2.
- The worktree is not clean. Inspect `git status` and preserve all existing edits, especially the user-authored `HANDOFF.md` changes, before proceeding.
- Web app: Next.js App Router in `apps/web`; API: FastAPI/SQLModel in `apps/api`; simulator: `simulator/`.
- Web API base is configured with `NEXT_PUBLIC_API_BASE_URL`. Cross-origin API deployments must allow the frontend origin.

## Delegation Rules

- Select one implementer per plan subtask. Do not start both models on one task unless an explicit comparison is requested. Do not start subagents or self-appointed reviewers.
- `kimi-k2.7-code` is the default for ordinary backend/API, frontend and tests. `gemini-4-hydrogen` is preferred for analytics, time series, batch data and alert rules; it can be a reserve for other tasks.
- Delegate to the selected model with `mcp__t3_code_direct__delegate_task`, using `target.model`, and wait for completion with `mcp__t3_code_direct__t3_thread_wait`. Do not claim delegation unless the tool returns a task/thread link and selected model.
- T3 `isolation: "worktree"` repeatedly failed in this project with `Unable to resolve the parent checkout commit`, even when Git had a valid HEAD. Workaround proven here: make a task branch manually from a clean base (`git switch -c stage-X.Y-name`), then delegate with `isolation: "shared"` so the executor uses the current project checkout/branch. Tell the executor explicitly to stay on that branch, touch only task-owned files and not commit. Do not run parallel tasks in the shared checkout.
- After completion, inspect the full diff, `git diff --check`, validate tests yourself, commit task changes on its task branch, merge into `main`, resolve only understood conflicts, and rerun integrated checks. Never discard unrelated/user changes.
- Git was initialized and task commits/merges work. No remote is configured in the project as last observed; do not push unless the user asks and a remote exists.

## Project Workflow

1. Read relevant parts of `AGENTS.md`, `PLAN.md`, `docs/api-contract.md`, and owning source files.
2. Confirm `git status`, current branch and HEAD before work. Keep one plan subtask per branch/chat/implementer.
3. For API changes, update `docs/api-contract.md` and add focused tests. Respect existing models and do not invent fake data.
4. From the repository root, run backend tests: `..\\.venv\\Scripts\\python -m pytest apps/api simulator -q` is for a shell currently in a child directory; at the repository root use ` .\\.venv\\Scripts\\python -m pytest apps/api simulator -q` (PowerShell command is `\.venv\Scripts\python -m pytest apps/api simulator -q`).
5. Run frontend checks from `apps/web`: `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run build`.
6. Update `PLAN.md` only when acceptance criteria and checks are satisfied.

## Important Existing Constraints

- LLM secrets only via `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`; API must use OpenAI-compatible `/chat/completions` and strict JSON validation.
- Voice endpoint `/api/voice` uses `python-multipart`; `faster-whisper` is an optional heavy dependency loaded lazily. Install it with `python -m pip install faster-whisper`; defaults/configuration are documented in `docs/api-contract.md`. Audio is temporary and must not be persisted.
- Open-Meteo is public/no-key, cached for 10 minutes, with a 5-second request timeout.
- Pesticide risk calculations use only persisted `PesticideField` records; no fabricated fields or map tiles. API returns fields within 3 km and active warnings based on `safe_after`.
- Do not run `npm audit fix --force` without separately evaluating the Next.js upgrade.
- Web tests are currently lint/typecheck/build; there is no dedicated component test stack.
- Keep the UI in Russian and use existing Next.js/TypeScript/Tailwind/CSS conventions.

## Next Task Prompt: Integrate Stage 6.1

Use this prompt in the next chat/turn after checking the branch and tools:

```text
Продолжи digital-hive. Stage 6.1 (объявления пчеловода и модерация) уже реализован делегированным исполнителем на `stage-6.1-rental-listings`, но не закоммичен и не слит. Сначала внимательно проверь текущий `git status`, весь diff ветки относительно `main` и сохранность пользовательских изменений. Не перезапускай реализацию и не стирай/не откатывай изменения `HANDOFF.md`.

Проверь область изменений, корректность API и модерации, новые тесты и frontend. Исправь только небольшие понятные проблемы этапа 6.1. Проверки уже прошли: из корня `\.venv\Scripts\python -m pytest apps/api simulator -q` (107 passed); из `apps/web`: `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd run build`; также `git diff --check`. Повтори проверки после любых правок. Не делегируй повторно без необходимости: исполнитель уже отработал.

Если diff и проверки в порядке, закоммить только файлы этапа 6.1 в этой ветке. Затем переключись на `main`, интегрируй task-ветку, разрешая только понятные конфликты, и повтори полный набор проверок на интегрированном состоянии. Только после успешной интеграции отметь 6.1 как `[x]` в `PLAN.md`. Не пушь: remote в проекте ранее не был настроен. Следующий пункт после интеграции — 6.2 «Каталог, карточка пасеки, оформление аренды» в отдельном task-цикле.
```
