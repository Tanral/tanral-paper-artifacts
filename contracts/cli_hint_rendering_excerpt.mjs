// Verbatim excerpt from the Tanral 2.5.2 (offline) experimental harness CLI
// (lines 818-951 of the local CLI task-output formatter).
//
// Published for peer-review transparency (Appendix D.7, Section 6.2):
//   - Shows all client-side GO / converge runtime hint strings and their exact gating logic.
//   - `bothHint` (line 824) and `needHint` (line 825) remain active across Tanral arms.
//   - `Quick diff check on pulled work:` (line 873) is gated by `TANRAL_NO_DIFF_HINT !== '1'`
//     and `r.build_on.some((b) => b.requirement || b.result?.summary)`.
//   - `selfCheckHint` (lines 841-845) is unreferenced dead code (0 references in CLI; 0/810 runs).
//   - `reviewChecklist` (`Adversarial peer-review probe`, lines 846-851) is emitted ONLY at
//     line 925 when optional server flag `peerReview=true` sets `r.review=true` AND
//     `TANRAL_NO_DIFF_HINT !== '1'`. `peerReview` was `false` across all 269 archived
//     Tanral 2.5.2 (offline) snapshots (0/269 snapshots; 0/810 runs).
//   - Contains zero server source code and zero Decision Engine logic.

    const doneHint = (id) =>
      g
        ? `When your task is finished: commit, then \`git push ${g.remote} HEAD:refs/heads/tanral/${id}\`, then \`tanral task done --note "what you did; anything left open"\`.`
        : 'When your task is finished: `tanral task done --note "what you did; anything left open"`.';
    const planHint = 'As soon as you have read the code and know which files you will change, register them so related agents leave them alone: `tanral task plan --paths FILE,FILE`.';
    const files = (list) => (list?.length ? list.join(', ') : 'none known yet');
    const bothHint = "Both requests come from the user and both must hold. If they seem to conflict, find one design that satisfies both; do not drop or weaken either, and keep the other work's and existing repository tests passing. If something truly cannot satisfy both, say exactly what in `tanral task done --note`.";
    const needHint = 'If your request needs changes in any of those files, do not implement it somewhere else instead. Register the files your request needs now, as if nobody else were working: `tanral task plan --paths FILE,FILE`. Tanral will tell you whether to wait and then build on that work. Meanwhile do only parts that need none of its files.';
    const remember = (commits) => {
      state.pulled = [...new Set([...(state.pulled ?? []), ...commits.filter(Boolean)])].slice(-20);
      saveState(ctx, state);
    };
    const touched = () => touchedFiles(root, state);
    const showDirectives = (r) => {
      if (r.directives?.length) {
        say('Control directives on your task:');
        for (const d of r.directives) say(`  [${d.kind}] ${d.message ?? ''} (by ${d.by})`);
      }
      if (r.out_of_plan_warnings?.length) {
        say('WARNING — your uncommitted/local edits overlap open earlier tasks:');
        for (const w of r.out_of_plan_warnings) say(`  ${w.id} by ${w.by}: ${files(w.files)}`);
      }
    };
    const selfCheckHint = [
      'Before committing, verify two common traps (zero extra rounds):',
      '  1. Mixed boundary inputs on BOTH default and non-default option values (e.g. None, empty string/list, 0/False, and normal values together in one call/collection, especially in sort/group/filter/compare paths).',
      '  2. Same-module idioms & sibling conventions (reuse the module’s own warning/echo/error helpers, match sibling classes’ base/Generic/subscript behavior, sync+async pairs, and resource cleanup/reset on close/exit).',
    ].join('\n');
    const reviewChecklist = [
      'Adversarial peer-review probe (spend ~30s trying to BREAK the pulled code with 1 quick command, not just skimming):',
      '  1. Mixed & boundary inputs: mix None, empty string/list, 0/False, and normal values TOGETHER in one call (especially in sort/group/filter/compare keys), and test BOTH True and False branches of every new option.',
      '  2. Sibling-class & public API parity: compare the new code against neighboring classes/functions in the SAME file (Generic/TypeVar subscripting like Cls[...], base class, __all__/__init__ exports, sync+async pairs, teardown/reset on close/exit).',
      '  3. All input sources & interactions: verify explicit args, defaults, env vars, flags vs non-flags, exact exception/exit behavior, and interaction with the other task.',
    ].join('\n');
    const goText = (r) => {
      if (r.accept_ready) {
        say(`GO (${r.task}): acceptance tests are ready. Run \`tanral task done\` again.`);
        return;
      }
      say(r.timed_out ? `GO (${r.task}) after a long wait: related work is still open. Expect to merge with it before you finish.` : `GO (${r.task}).`);
      showDirectives(r);
      if (r.build_on?.length) {
        remember(r.build_on.map((b) => b.result?.commit));
        say('Related work is finished. Before you edit the files it changed, pull it, inspect its diff, and build on top of it:');
        for (const b of r.build_on) {
          const cmdline = pullCommand(root, b.result, b.topology);
          if (cmdline) say(`  ${cmdline}`);
          if (b.result?.base_commit && b.result?.commit) say(`  Inspect diff: git diff ${b.result.base_commit}..${b.result.commit}`);
          say(b.requirement ? `  ${b.id} by ${b.by} changed ${files(b.files)}. It did: "${short(b.requirement, 2500)}"` : `  ${b.id} by ${b.by} changed ${files(b.files)}.`);
          if (b.result?.summary) say(`  Its change summary:\n    ${String(b.result.summary).replace(/\n/g, '\n    ')}`);
          if (b.tests?.length) say(`  Its tests: ${b.tests.join(', ')}. Keep them passing and run them with yours.`);
          if (b.result?.note) say(`  Its note: ${short(b.result.note, 400)}`);
          if (b.handoff) say(`  Its handoff: ${[b.handoff.done && 'done: ' + short(b.handoff.done, 300), b.handoff.open && 'open: ' + short(b.handoff.open, 300)].filter(Boolean).join(' | ')}`);
        }
        if (process.env.TANRAL_NO_DIFF_HINT !== '1' && r.build_on.some((b) => b.requirement || b.result?.summary)) {
          say('Quick diff check on pulled work: verify mixed None/empty/normal values on both default & non-default branches and sibling module conventions (base/Generic, echo/error idioms, sync+async, close/reset). If you find a concrete bug, fix it in your commit (with a test) and mention it in `tanral task done --note`.');
        }
      }
      if (r.avoid?.length) {
        say('Related work is still in progress. Do not edit its files until it is done:');
        for (const a of r.avoid)
          say(
            `  ${a.id} by ${a.by} is changing ${files(a.files)}${a.same_directory_conflict ? ' (SAME DIRECTORY — wait or use a separate git worktree!)' : a.judged_unrelated ? ' (judged unrelated, but it changes files you change)' : ''}.${a.requirement ? ` It does: "${short(a.requirement, 2500)}"` : ''}`,
          );
        say('  ' + needHint);
      }
      if (r.pending?.length)
        for (const a of r.pending)
          say(`${a.id} by ${a.by} has not said which files it will change.${a.requirement ? ` It does: "${short(a.requirement, 2500)}".` : ''} Register the files your request needs as soon as you know them: \`tanral task plan --paths FILE,FILE\`.`);
      const related = [...(r.build_on ?? []), ...(r.avoid ?? []), ...(r.pending ?? [])].map((x) => x.id);
      if (related.length) say(bothHint);
      if (r.impact) {
        const coupledContracts = r.impact.contracts ?? [];
        const coupledSymbols = r.impact.symbols ?? [];
        if (coupledContracts.length || coupledSymbols.length) {
          say('Dependency graph context:');
          if (coupledSymbols.length) say('  Related symbols: ' + coupledSymbols.slice(0, 10).join(', '));
          for (const c of coupledContracts.slice(0, 4)) say(`  Contract ${c.id}${c.inherited_org ? ' [ORG:' + c.source_project + ']' : ''}: "${short(c.text, 240)}"`);
        }
      }
      if (!r.your_files?.length && !related.length) say(planHint);
      say(doneHint(r.task));
    };
    const convergeText = (r) => {
      showDirectives(r);
      if (r.decision === 'wait') {
        if (r.converge_role === 'author_awaiting_review') {
          say(`Still WAIT (${r.task}): ${r.waiting_for.map((w) => `${w.id} by ${w.by}`).join(', ')} is doing a quick peer review of your commit${r.waited_minutes ? ` (${r.waited_minutes} min so far)` : ''}. Run \`tanral task wait\` again.`);
        } else {
          say(`Still WAIT (${r.task}): ${r.waiting_for.map((w) => `${w.id} by ${w.by}`).join(', ')} is still working on top of your work${r.waited_minutes ? ` (${r.waited_minutes} min so far)` : ''}. Do not stop yet: run \`tanral task wait\` again.`);
        }
        return;
      }
      remember((r.pull ?? []).map((x) => x.result?.commit));
      const todo = (r.pull ?? []).filter((x) => !contains(root, x.result?.commit));
      if (r.timed_out) say(`GO (${r.task}): ${r.waiting_for.map((w) => w.id).join(', ') || 'related work'} is still open after ${r.waited_minutes} min; you can finish without it.`);
      if (todo.length) {
        if (r.review) {
          say(`GO (${r.task}): related work built on yours is ready for a quick peer review. Pull it first:`);
          for (const x of todo) {
            const cmdline = pullCommand(root, x.result, x.topology);
            if (cmdline) say(`  ${cmdline}`);
            if (x.result?.base_commit && x.result?.commit) say(`  Inspect diff: git diff ${x.result.base_commit}..${x.result.commit}`);
            say(`  ${x.id} by ${x.by} changed ${files(x.files)}. Its requirement: "${short(x.requirement, 2500)}"`);
            if (x.result?.summary) say(`  Its change summary:\n    ${String(x.result.summary).replace(/\n/g, '\n    ')}`);
            if (x.result?.note) say(`  Its note: ${short(x.result.note, 400)}`);
          }
          if (process.env.TANRAL_NO_DIFF_HINT !== '1') say(reviewChecklist);
          say(`Review decision (${todo.map((x) => x.id).join(', ')} is waiting briefly for your verdict):`);
          say(`  - If every adversarial probe passes with no bug or mismatch: change NOTHING, push only if git made a merge commit (\`git push ${g?.remote ?? 'origin'} HEAD:refs/heads/tanral/${r.task}\`), then run \`tanral task done --review-note "probed <specific edge cases>; all passed"\`.`);
          say(`  - If a probe breaks the code or finds a real omission (e.g. mixed None/empty/falsy crash, missing Generic/sibling API parity, broken default/env/input-source handling, missing cleanup or async counterpart): fix it cleanly, add/run a test, commit, \`git push ${g?.remote ?? 'origin'} HEAD:refs/heads/tanral/${r.task}\`, then run \`tanral task done --reviewed-fix "what bug you fixed"\`.`);
        } else if (r.converge_role === 'author_awaiting_review') {
          say(`GO (${r.task}): peer review found and fixed an issue. Pull the reviewed commit so you both end on the exact same code:`);
          for (const x of todo) {
            const cmdline = pullCommand(root, x.result, x.topology);
            if (cmdline) say(`  ${cmdline}`);
            if (x.result?.reviewed_fix) say(`  ${x.id} fixed: "${short(x.result.reviewed_fix, 400)}"`);
          }
          say(`After pulling, change nothing else. Push if needed (\`git push ${g?.remote ?? 'origin'} HEAD:refs/heads/tanral/${r.task}\`) and run \`tanral task done\` again.`);
        } else {
          say(`GO (${r.task}): related work built on yours is done. Pull it so you both end on the same code:`);
          for (const x of todo) {
            const cmdline = pullCommand(root, x.result, x.topology);
            if (cmdline) say(`  ${cmdline}`);
            say(`  ${x.id} by ${x.by} changed ${files(x.files)}.`);
          }
          say(`After pulling, change nothing else: ${todo.map((x) => x.id).join(', ')} built on your work, already took both requests into account and has finished, so any further edit would leave you two on different code. If you see a real problem, describe it in \`tanral task done --note\` instead.`);
          say(`Then push if git made a new commit (\`git push ${g?.remote ?? 'origin'} HEAD:refs/heads/tanral/${r.task}\`) and run \`tanral task done\` again.`);
        }
      } else if (!r.timed_out) {
        if (r.converge_role === 'author_awaiting_review') say(`GO (${r.task}): peer review completed with no changes needed. Run \`tanral task done\` again to finish.`);
        else say(`GO (${r.task}): nothing more to pull. Run \`tanral task done\` again to finish.`);
      } else say('Run `tanral task done` again to finish.');
    };
