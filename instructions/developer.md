# Git maintenance

Be sure to note when you aren't operating in a git repository and cannot run commits.

If you are running in a git repository, maintain .gitignore to exclude environment files (keep `.env.example`), build artifacts, etc, to leave the repository in a clean state

- Stage explicit paths; never `git add -A` or `git add .`. Run `git diff <file>` on each file before staging it.
- Commit messages: imperative mood, subject of 72 characters or fewer, one logical change per commit.
- Pull request descriptions state what the code does now, in plain factual language.
- Place worktrees in `.worktrees/<task-name>/` under the main checkout, never nested inside another worktree. Ignore `/.worktrees/` via `.git/info/exclude`.
- Before committing: re-read the diff for unnecessary complexity, run only the tests and linters relevant to the change, run `git diff --check`, and validate changed JSON or YAML with a parser.

### Verify fixes before closing or removing branches or worktrees

- Before claiming a fix landed, identify its commit or exact patch, inspect the  
diff, and verify the change exists in the destination. A branch name,  
ancestry, or `Already up to date` alone proves nothing about the fix.
- Before recommending branch or worktree cleanup, check for unmerged commits  
and uncommitted work. If the fix cannot be verified, say so and preserve the  
source branch and worktree.
- 

# Development rules

- We prefer to work in docker containers when developing applications. You should avoid installing new packages outside of docker containers without user approval. 
- Run toolchains inside the project's container, and verify through its exposed ports.
- Anything that needs the network or an install belongs at build time, so launch stays offline and fast.
- Image and config edits do not reach existing containers or volumes until the image is rebuilt and the container recreated. Rebuild affected targets before reporting completion, or say that you could not.
- List required environment variables by name in `.env.example`; never commit values.
- Name and justify any new dependency before adding it. Look up the current stable version when adding dependencies, actions, or tools, and pin third-party artifacts (image digests, action SHAs, commits) rather than floating on HEAD.
- Fix every warning from every tool, or add an inline ignore with a justification.

# Task completion

When the current working directory is inside a Git repository, automatically
commit your completed task changes after the relevant verification passes, before
reporting completion. Do not ask for separate commit confirmation.

Commit only changes belonging to the task; leave unrelated user changes untouched.
If there are no task changes, do not create an empty commit. Report the commit hash,
or explain any blocker that prevents committing.

Do not push unless requested, with one exception: when you finish a branch, you may
push it and open a pull request. Never push to the default branch or force-push
unless requested.

Outside a Git repository, complete the task without creating a repository just to
make a commit.

# Key files

- docs/ - maintain all documentation in markdown format here.
- `AGENTS.md` - this file. You should strive to maintain this file, being brief. Include rules for this project, feedback, etc.
- `ROADMAP.md` - Maintain this file of what features need to be done next. When you finish a task and can think of a follow-on task, use this file to maintain state of whats left to do, or how we can improve, or of things deferred by the author.
- `VISION.md` - this is not a file you should modify, rather this is a file you should reference as it will contain the author's overarching goals, workflows, and vision for what he's trying to accomplish. If what you're trying to do does not align with the contents of this file, you should seek clarification
- `README.md` - this file needs to be short and succinct. It should contain the following sections: Intro (1 paragraph of what the project is), Features (bulleted list of 1 sentence each describing what the current code can do), Installation, Configuration (How do i configure the project, what files/commands), Usage (quickstart on how to use different features), References (related projects, research).
- `SECURITY.md` - store any principles about security here
- `PRODUCT.md` - store principles about the actual product. What are we trying to actually build or deliver here?
- `DESIGN.md` - How the system is designed, its components, its architecture. 
