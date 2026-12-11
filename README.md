# Gauntlet orchestrator

A local, single-process orchestrator for coding agents. Work items go into a
queue in SQLite. For each item, a worker agent implements the change on its
own branch, then a sequence of reviewer agents assesses the resulting commit.
The branch is merged to main only when every reviewer approves that exact
commit.

Agents are defined in a separate repository, read at a pinned ref. Every run
records which definitions commit, agent version and model produced it.

A three-minute video explains the ideas behind gauntlet: a loop of reviewer
agents in place of a person reviewing every round, which a developer's own
branch can go through before its pull request; one set of team rules in place
of each developer's private prompts; reviewers that, unlike skills, no change
can skip; a record of every check that agents can learn from; where gauntlet
fits in the process; and how people's time moves to the architecture and the
qualities the code needs, because a pull request reaches them only after it
has passed the gauntlet. The file is
[docs/video/out/gauntlet.mp4](docs/video/out/gauntlet.mp4).

https://github.com/user-attachments/assets/879c73fa-d2d0-440c-a444-ada1f6a902ae

![Pipeline: a queued item goes to the worker, then through the reviewers in order, then to main. A rejection sends the blocking findings back to the worker.](docs/pipeline.svg)

## Why

A single coding agent asked to "implement this and make it good" has to hold
every standard in mind at once: the task, the house style, the architecture
rules, the test expectations. In practice it satisfies some and misses others,
and a person ends up doing the review. A long prompt that lists every rule
makes this worse, because each rule gets less attention. There is also no
record of which instructions an agent ran under, which model it used, or what
was checked before a change landed.

Gauntlet splits the work into one agent that writes and any number that judge.
Each reviewer has a short context about one concern and a strict output
format: a verdict and a list of findings, each `blocking` or `advisory`. A
change is accepted only when it gets through all of them in sequence.

- The reviewers are an open set. Each one is a directory of prompt files and an
  entry in `agents.edn`; adding, removing or reordering reviewers is an edit to
  that file. The starting definitions have five: comments, language,
  architecture, factoring and test coverage.
- Each reviewer is cheap and focused. Simple checks can run on a small model and
  judgment-heavy ones on a larger one.
- Cheap checks run first, and the first rejection ends the round, so expensive
  reviewers do not spend money on a change that is going back anyway.
- Every verdict is stored against the commit it assessed.

> [!NOTE]
> The worker never talks to a person. The spec it is given is the only
> description of the work, and the reviewers judge the change against the same
> spec. A good spec says what should be true when the work is done.

A developer can also send a branch they wrote through the same loop before
its pull request. `bb review` runs the reviewers on it, and the worker fixes
what they reject on a new branch, so developers can keep working the way they
do now. See [Running your own branch through the gauntlet](#running-your-own-branch-through-the-gauntlet).

Either way, a change reaches a person's code review only after it has passed
every reviewer. The checks the team's rules describe are already done, so the
person reviewing it can spend their time on what only a person can judge: is
this the right change, and does it fit how the system should grow. Less work
waits on human review, and the team's effort goes into the architecture and
into describing the qualities the code needs, which the reviewers then check
on every change.

[docs/overview.md](docs/overview.md) goes further, with examples taken from a
real queue: a complete agent definition, how agents reference context files,
what a rejection looks like and how it reaches the worker, the database tables,
and one item that took seven passes to merge. DESIGN.md explains why gauntlet is
built the way it is; TODO.md records the current state and open work.

## Getting started

Gauntlet is two repositories: this one, and
[gauntlet-agent-defs](https://github.com/david-mcneil/gauntlet-agent-defs),
which holds the agent prompts. The default config expects them side by side,
with the definitions in a directory named `agent-defs`:

```
git clone https://github.com/david-mcneil/gauntlet.git orchestrator
git clone https://github.com/david-mcneil/gauntlet-agent-defs.git agent-defs
cd orchestrator
```

The definitions repository is a starting point. Its rules are placeholders;
replace them with your project's own and commit them there.

The setup scripts need [babashka](https://babashka.org).

```
bb init ~/projects/myproject     # create gauntlet.edn pointing at the project repo
bb doctor                        # check everything; prints the next step
```

`bb doctor` checks the tools, the config, the project repo, the agent
definitions, the runtime, the reviewer input commands, the budget and the
queue, in that order. It stops at the first problem and prints how to fix it.
When nothing is wrong, it says what to do next with the queue. Run it again
after each step.

Other tasks:

```
bb runtime fake|docker    # switch runtimes; docker also sets :user to your uid:gid
bb auth subscription|api-key   # Docker runtime: use your Claude plan or an API key
bb login                  # get the token or key and store it for the Docker runtime
bb bootstrap              # queue a work item that sets up the project for the reviewer inputs
bb build-image            # build the agent image from docker/agent
bb tasks                  # list tasks
```

Working with the queue:

```
echo "Describe the change" | bb add "Title" -
echo "What it does" | bb review "Title" my-branch -   # run a branch you wrote through the gauntlet
bb list
bb show 1                        # runs, verdicts, findings
bb trace 1                       # the path the item took through the agents
bb requeue 1                     # retry a needs_human item
bb spent                         # today's spend against the daily budget

clojure -M:run run-next          # process the next item
clojure -M:run watch             # keep processing; wait for new items
clojure -M:run agents            # loaded agent definitions and versions
clojure -M:test                  # tests (fake runtime, no API calls)
```

The `bb` queue commands start in a fraction of a second; they read and write
the SQLite database through the go-sqlite3 babashka pod (downloaded on first
use). Each has a `clojure -M:run` equivalent with the same output, which takes
a few seconds to start the JVM. Running items (`run-next`, `run-all`,
`watch`) stays on the JVM. `bb add` works while `watch` is running.

With `:runtime {:type :fake}` the pipeline runs end to end with stand-in
agents that commit a placeholder change and approve. They still merge into
the project's main branch, so use a throwaway repo or a trial branch
(`:main-branch`).

## Adding work

A work item is a title and a spec. Queue one with `add`:

```
bb add <title> <spec-file>
```

The spec comes from a file, or from standard input when the file is `-`:

```
# from a file
bb add "Division" specs/division.md

# a one-liner
echo "Add a divide function to calc.core." | bb add "Division" -

# several lines
bb add "Division" - <<'EOF'
Add a divide function to calc.core.

- (divide a b) returns a / b.
- Dividing by zero throws ex-info with the message "division by zero"
  and {:a a :b b} as data.
- Add tests for both cases.
EOF
```

`add` prints the new item's number (`queued item 3`). Nothing runs until you
process the queue:

```
clojure -M:run run-next     # process one item until it is merged, needs you, or stops
clojure -M:run run-all      # keep going until the queue is empty or something stops it
clojure -M:run watch        # keep going, and wait for new items when the queue is empty
```

All three print progress as it happens: the item being picked up, each round,
each agent as it starts and finishes (with time and estimated cost), the
worker's summary and commit, reviewer input commands, and every verdict with
its findings:

```
23:33:45 item 4 "Basic arithmetic": starting
23:33:45   round 1
23:33:45   worker (claude-sonnet-5) implementing from 239f235 ...
23:36:02   worker finished in 2m17s, ~$0.38
23:36:02   worker committed fc2754b: Added subtract, multiply and divide with tests.
23:36:02   comments (claude-haiku-4-5-20251001) reviewing fc2754b ...
23:36:20   comments finished in 18s, ~$0.02
23:36:20   comments: REJECT - divide has no docstring.
23:36:20       [blocking] C1 src/calc/core.clj:14 Public function divide has no docstring.
23:36:20   round 2: rejected by comments, back to the worker
...
23:41:07 item 4: merged at 9ac31e2d0b41
```

`watch` runs until you stop it with Ctrl-C. You can add items from another
terminal while it runs. It checks an empty queue every 30 seconds
(`watch 10` checks every 10). When the daily budget is reached it sleeps until
just after midnight; after a usage limit it retries every 15 minutes; if the
credential is rejected it exits, since retrying will not help. Items that end
in `needs_human` are reported and it moves on to the next one. It reloads the
agent definitions before each item, so committed changes to agent-defs apply
without restarting it.

### Seeing an item's path

`bb trace <id>` (or `clojure -M:run trace <id>`) shows which agents worked on
an item, in what order, and each time the work went back to the worker. The
flow section has one line per pass; a pass starts each time the worker runs:

```
#5 basic calc   merged at 7bc76c4
2 worker run(s), 6 review(s), ~$0.62, 7m27s since queued

flow (one line per pass; ↺ = sent back to the worker):
   1  worker → comments ✗  ↺
   2  worker → comments ✓ → language ✓ → architecture ✓ → factoring ✓ → test-coverage ✓ ⇒ merged

pass 1
  ├ worker         ● implemented  4896f0c → 811b666   1m28s ~$0.14
  │     "Added add, subtract and multiply with tests."
  └ comments       ✗ REJECT       811b666               19s ~$0.03
      [blocking] C1 src/gauntlet/calculator.clj:4 Public function 'add' is missing a docstring. ...
  ↺ back to the worker with 3 blocking finding(s)

pass 2
  ...
```

Below the flow, each pass lists every run with its commits, time and
estimated cost, the worker's summary of its change, and the findings of any
rejection. Errors, interruptions, `needs_human` stops and requeues appear
where they happened. Colors are used on a terminal unless `NO_COLOR` is set.

### Stopping and restarting

Stopping `run-next`, `run-all` or `watch` at any point (Ctrl-C or `kill`) and
starting again continues where it left off:

- The running agent's container is stopped along with the orchestrator.
- The item keeps its status (`implementing` or `reviewing`). A worker that was
  interrupted starts that round again from the last fetched commit; its
  unfinished work is discarded. Reviewer approvals already recorded for the
  commit are reused.
- On the next start, runs left in `running` are marked `interrupted`, and a
  merge that moved main but was not recorded is recognised and completed.
- Reviewer input reports are written atomically, and a checkout left by an
  interrupted input command is removed before the retry.
- Only one of `run-next`, `run-all` and `watch` can process a queue at a time
  (a lock on `data/gauntlet.lock`). A second one exits with a message.

After `kill -9` the orchestrator cannot stop the agent's container, which keeps
running (and using your plan) until the next start removes it. Agent
containers carry a `gauntlet.data-dir` label for this. The cost of an
interrupted run is not recorded.

### What the agents see

The worker gets the title and spec as `/task/task.md`:

```
# <title>

<spec>
```

Reviewers get the same file, so they judge the change against what was asked.
The spec is the only description of the work that any agent receives; there is
no conversation with the worker.

### Writing a spec

- Say what should be true when the work is done, not only what to do. The
  worker and reviewers both check against it.
- Keep one item to one change. Smaller items are cheaper and easier to review,
  and a rejection sends back less work.
- Name files, namespaces or functions when you know them.
- If the change needs a new dependency, say why in the spec. The example
  architecture rules in agent-defs (rule A4) reject new dependencies without a
  justification in the task.
- If the task cannot be done as written, the worker reports it as blocked and
  the item goes to `needs_human` with the worker's explanation.

### Order and state

Items run one at a time. `run-next` first continues an item already in
progress (`implementing` or `reviewing`), then takes the oldest `queued` item.
Use `list` to see every item and its status, and `show <id>` for its runs,
verdicts and findings.

An item in `needs_human` stays there until you act. `show <id>` gives the
reason. Fix the cause (for example, reword the task in a new item, or fix
something in the project), then either `requeue <id>` to retry it from the step
it failed in, or leave it and queue a new item. There is no command yet to edit
or delete a queued item.

A review item ends as `approved` instead of `merged` (see the next section).

`bb bootstrap` is a shortcut that queues a "Project setup" item written from
the reviewer input commands in `gauntlet.edn`.

## Running your own branch through the gauntlet

A review item takes a branch a person wrote through the gauntlet before it goes
into a pull request. The reviewers check it first. When one rejects it, the
worker fixes the findings and the reviewers check again, as for any other item.
The worker's commits go on `gauntlet/<id>`; your branch is not changed, and
nothing is merged or pushed. You keep writing code as you do now.

```
bb review <title> <branch> [description-file]   # description-file may be - for stdin

echo "Adds divide to calc.core; dividing by zero throws ex-info." | bb review "Division" divide -
clojure -M:run run-next
```

- The branch must exist in the project repo (`:repo` in `gauntlet.edn`).
- The reviewers check the branch's own commits: from where it left main to its
  tip when the review starts. They get the title and description in place of a
  spec, so say what the change should do; without a description they can only
  judge the code.
- When every reviewer approves, the item is `approved` and `gauntlet/<id>`
  points at the approved commit: your branch's tip if nothing was rejected,
  otherwise your commits followed by the worker's fixes. Open the pull request
  from `gauntlet/<id>`. `bb trace <id>` shows what each reviewer found and what
  the worker changed.
- After `:max-rounds` rejections the item goes to `needs_human`, as for any item.
- Review items share the queue with other items and run one at a time.

## Pipeline

```
queued -> implementing -> reviewing -> merged
               ^              |
               +-- rejected --+      at most :max-rounds times
```

A review item starts with the reviewers, because the branch already has the
change, and is not merged:

```
queued -> reviewing -> approved           (gauntlet/<id> at the approved commit)
           ^     |
           |     +-- rejected --> implementing      at most :max-rounds times
           +--------------------------+
```

- **implementing**: the worker gets a fresh clone at the branch tip, the task,
  and on later rounds the blocking findings from the last rejection. The
  orchestrator fetches the clone's `HEAD` into `gauntlet/<id>` in the project
  repo. Uncommitted changes are discarded.
- **reviewing**: reviewers run in `:order`, each on its own fresh read-only
  clone of the head commit. The first rejection ends the round. A reviewer's
  earlier approval of the same commit, at the same agent version and model,
  is reused instead of running it again.
- **merge**: main is moved from the item's base commit to the approved head.
  If main has moved since the work started, the item goes to `needs_human`
  (automatic rebase is not implemented yet).
- **needs_human**: the worker reported `blocked`, made no commits, an agent
  failed or wrote invalid output, or the round limit was reached. `requeue <id>`
  returns the item to the step it failed in with a fresh round count.

A reviewer's verdict must be `reject` exactly when it has at least one
`blocking` finding; anything else is treated as invalid output.

## Isolation

- Each run gets its own directories under `data/runs/<run-id>/`: `work`
  (a clone), `task`, `inputs`, `out`, and `system.md` (the assembled context).
  Nothing else is mounted into the container.
- Clones are made over `file://` and have no remote. The orchestrator only
  fetches from a clone an agent has written to; it does not run other git
  commands in it, because the agent controls that clone's hooks and config.
- Only the orchestrator writes to SQLite and to the project repo.
- Agent definitions are read from the git object store at the configured
  ref, so neither agents nor uncommitted edits can change them.
- Checkouts leave out `CLAUDE.md` and `CLAUDE.local.md` at any depth,
  `.claude/` and `.mcp.json` (a sparse checkout; the files stay in the
  commits). Code under review therefore cannot add instructions, hooks or MCP
  servers to an agent's context. With API key auth, Claude Code also runs with
  `--bare`.

Containers have network access, which the agent needs to reach the API. They
can reach anything else on the network too.

## Spend control

- Each agent has a `:model` and a per-run `:max-budget-usd` in `agents.edn`,
  passed to Claude Code as `--model` and `--max-budget-usd`.
- Before each run, the orchestrator adds the agent's cap to today's recorded
  spend and does not start the run if the total would exceed
  `:daily-budget-usd`. The item stays where it is and resumes on the next
  `run-next`.
- Cost and token counts come from Claude Code's JSON output and are stored
  on each run.

Runs are sequential. Running items in parallel would need a lock around item
selection and the merge step.

## Docker runtime

Build the agent image (add whatever the target project needs to build and
test):

```
docker build -t gauntlet-agent docker/agent
```

Then set `:runtime` in `gauntlet.edn` (`bb runtime docker`) and choose how
Claude Code authenticates (`bb auth ...`):

- `:auth :subscription` uses a Claude plan, through a token from
  `claude setup-token`. Runs count against the plan's usage limits. When a run
  hits a limit the pipeline stops and leaves the item where it was; `run-next`
  after the limit resets continues from there. Dollar figures are
  API-equivalent estimates.
- `:auth :api-key` (the default) uses an API key and is billed per token.
  Claude Code runs with `--bare`, which accepts only an API key.

`bb login` gets the credential and stores it. For a subscription it runs
`claude setup-token` in a throwaway container (Claude Code does not need to be
installed on the host), then asks you to paste the token. It writes the
credential to `~/.config/gauntlet/env` with permissions 600 and sets
`:env-file` in `gauntlet.edn`. The orchestrator passes that file to
`docker run --env-file`, so the credential is never exported in a shell or
shown on a command line. Without `:env-file`, the credential variable is
passed through from the orchestrator's environment instead.

Only agent containers receive the credential. Containers that run reviewer
input commands (tests, coverage) do not, since they execute project code.

Other settings:

- `:user` should match the owner of `data/`, so that the container can write
  to the run directories and the orchestrator can fetch from them.
  `bb runtime docker` sets it to your uid:gid.
- If the orchestrator itself runs inside a container that talks to the host's
  Docker daemon, set `:host-path-map` so that bind mounts use host paths.
- Reviewer inputs (`:inputs` in the config, such as test results and coverage)
  run in the same image, in their own clone of the commit under review.

The command line construction is covered by tests, the mounts have been
checked against a real Docker daemon, and full runs with Claude Code have been
done with `:auth :subscription`.

## Project repo

`:repo` should be a clone dedicated to the orchestrator. If `main` is checked
out there, the merge uses `git merge --ff-only` so the working tree follows;
otherwise it updates the ref directly, failing if `main` has moved.

## Layout

```
src/gauntlet/cli.clj              commands
src/gauntlet/pipeline.clj         state machine, worker and reviewer steps, merge
src/gauntlet/defs.clj             loads and versions agent definitions
src/gauntlet/db.clj               SQLite schema and queries
src/gauntlet/git.clj              clones, fetch, fast-forward
src/gauntlet/runtime.clj          AgentRuntime protocol
src/gauntlet/runtime/docker.clj   Claude Code in a container
src/gauntlet/runtime/fake.clj     stand-in agents for tests and dry runs
bb/tools/doctor.clj               setup checks (bb doctor)
bb/tools/setup.clj                bb init, bb runtime, bb build-image
```

## Tables

`work_items`, `events` (status history), `runs` (one per agent execution,
with defs commit, agent version, model, input and output commit, cost),
`verdicts` (one per reviewer run, keyed by commit) and `findings`.

![Database tables: work_items, events, runs, verdicts and findings, with arrows from each foreign key to the table it references.](docs/tables.svg)

[docs/overview.md](docs/overview.md#what-is-recorded-the-database-tables)
describes what each table is used for.
