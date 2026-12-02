// @tanral/contracts — Single source of truth for Tanral 2.5.2-neon wire schemas,
// JSON-RPC methods, enums, runtime validation, and OpenAPI 3.1 generation.
import { createHash } from 'node:crypto';

export const CONTRACT_VERSION = '2.5.2-neon';

export const SPEC_SCOPES = Object.freeze(['org', 'project', 'path', 'task']);
export const SPEC_AUTHORITIES = Object.freeze(['user_binding', 'contract', 'agent_proposal', 'preference']);
export const AUDN_OPS = Object.freeze(['ADD', 'UPDATE', 'SUPERSEDE', 'SUPERSEDE_PENDING', 'NOOP']);

export const TASK_STATUSES = Object.freeze([
  'judging',
  'active',
  'waiting',
  'done',
  'abandoned',
  'lease_expired',
]);

export const CONVERGE_STATES = Object.freeze(['pending', 'released', 'timed_out', 'done']);

export const DIRECTIVE_KINDS = Object.freeze(['ABORT', 'REBASE_NOW', 'YIELD', 'NOTE']);

export const TOPOLOGY_KINDS = Object.freeze([
  'isolated',
  'same_host_worktree',
  'same_directory',
]);

export const EVENT_KINDS = Object.freeze([
  'replaced',
  'start_wait',
  'wait_need',
  'wait_released',
  'wait_timed_out',
  'done',
  'abandoned',
  'lease_expired',
  'task_resumed',
  'directive_set',
  'same_dir_conflict',
  'rev_recheck',
  'out_of_plan_warning',
  'regression_blocked',
  'regression_passed',
  'gate_partner_open',
  'gate_pull_first',
  'gate_follower_open',
  'gate_changed_after_pull',
  'converge_need',
  'converge_released',
  'converge_timed_out',
  'converged',
  'converge_kept_changes',
  'review_requested',
  'review_fixed',
  'decision',
  'contract',
  'graph_updated',
  'accept_ask',
  'accept_added',
  'accept_submitted',
  'gate_accept_pending',
  'accept_wait_released',
  'gate_accept_passed',
  'gate_accept_failed',
  'gate_accept_error',
  'accept_gave_up',
  'accept_disputed',
  'accept_withdrawn',
  'scope_enforcement_failure',
]);

const str = (max, { required = false, pattern = null, enumValues = null, desc = '' } = {}) => ({
  type: 'string',
  maxLength: max,
  required,
  ...(pattern ? { pattern } : {}),
  ...(enumValues ? { enum: enumValues } : {}),
  description: desc,
});
const num = ({ min = null, max = null, required = false, desc = '' } = {}) => ({
  type: 'number',
  required,
  ...(min !== null ? { minimum: min } : {}),
  ...(max !== null ? { maximum: max } : {}),
  description: desc,
});
const bool = ({ required = false, desc = '' } = {}) => ({
  type: 'boolean',
  required,
  description: desc,
});
const strArr = (maxItems, maxLen, { required = false, desc = '' } = {}) => ({
  type: 'array',
  maxItems,
  items: { type: 'string', maxLength: maxLen },
  required,
  description: desc,
});
const obj = ({ required = false, desc = '' } = {}) => ({
  type: 'object',
  required,
  description: desc,
});

// Declarative action schemas shared by REST (/v1/:action), WebSocket JSON-RPC, and OpenAPI.
export const ACTION_SCHEMAS = Object.freeze({
  whoami: {
    summary: 'Return authenticated agent identity and project metadata',
    idempotent: false,
    fields: {},
  },
  task_start: {
    summary: 'Register a new task with optional worktree topology, lease, and idempotency key',
    idempotent: true,
    fields: {
      session: str(64, { required: true, desc: 'Client session identifier' }),
      requirement: str(8000, { required: true, desc: 'Full user requirement text' }),
      paths: strArr(40, 300, { desc: 'Initial planned file paths' }),
      workspace: str(64, { desc: 'Hashed workspace directory identifier' }),
      git_common_dir: str(64, { desc: 'Hashed git common-dir identifier for same-host worktree detection' }),
      is_worktree: bool({ desc: 'Whether checkout is a linked git worktree' }),
      branch: str(200, { desc: 'Current git branch name' }),
      base_commit: str(64, { desc: 'Base git commit SHA at task start' }),
      lease_seconds: num({ min: 5, max: 21600, desc: 'Optional heartbeat lease TTL in seconds' }),
      client_request_id: str(128, { desc: 'Idempotency key for safe retries' }),
    },
  },
  task_plan: {
    summary: 'Register files the task plans to edit; may return WAIT if overlapping an earlier open task',
    idempotent: true,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n)' }),
      paths: strArr(40, 300, { required: true, desc: 'Planned file paths or globs' }),
      touched: strArr(80, 300, { desc: 'Files currently modified in git' }),
      client_request_id: str(128, { desc: 'Idempotency key for safe retries' }),
    },
  },
  task_wait: {
    summary: 'Event-driven wait until blocking or converging peer tasks change state',
    idempotent: false,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n)' }),
      seconds: num({ min: 0, max: 55, desc: 'Max wait duration in seconds' }),
      paths: strArr(40, 300, { desc: 'Concrete file paths needed' }),
      touched: strArr(80, 300, { desc: 'Files currently modified in git' }),
      since_event_id: num({ min: 0, desc: 'Last observed project event cursor' }),
    },
  },
  task_done: {
    summary: 'Finish a task (or finalize convergence) after commit/push and regression checks',
    idempotent: true,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n)' }),
      abandon: bool({ desc: 'Abandon the task instead of completing it' }),
      commit: str(64, { desc: 'Final git commit SHA' }),
      branch: str(200, { desc: 'Pushed branch name' }),
      remote: str(300, { desc: 'Sanitized git remote URL' }),
      note: str(1000, { desc: 'Summary note or reason' }),
      summary: str(1600, { desc: 'Structured diff/symbol summary for downstream peers' }),
      changed: strArr(80, 300, { desc: 'Changed files relative to base' }),
      symbols: strArr(60, 160, { desc: 'Modified or added symbols (file:symbol) for dependency graph indexing' }),
      contains: strArr(40, 64, { desc: 'Peer commit SHAs already present in HEAD history' }),
      touched: strArr(80, 300, { desc: 'Files modified in workspace' }),
      keep: str(1000, { desc: 'Justification for keeping post-pull edits during convergence' }),
      reviewed_fix: str(1000, { desc: 'Summary of bug fixed during peer review convergence' }),
      review_note: str(1000, { desc: 'Brief summary of adversarial edge cases probed during peer review' }),
      base_commit: str(64, { desc: 'Base commit before task changes for peer diff review' }),
      regression: obj({ desc: 'Baseline regression guard result metadata' }),
      accept: obj({ desc: 'Executable peer acceptance gate run results bound to commit' }),
      client_request_id: str(128, { desc: 'Idempotency key for safe retries' }),
    },
  },
  task_status: {
    summary: 'Return open and converging tasks for the project along with current project revision',
    idempotent: false,
    fields: {
      session: str(64, { desc: 'Filter own tasks by session' }),
    },
  },
  task_heartbeat: {
    summary: 'Renew active task lease, report touched files, and receive pending directives or conflict alerts',
    idempotent: false,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n)' }),
      touched: strArr(80, 300, { desc: 'Current modified files in workspace' }),
      lease_seconds: num({ min: 5, max: 21600, desc: 'Optional updated lease TTL' }),
    },
  },
  task_resume: {
    summary: 'Take over an abandoned or lease-expired task, preserving planned paths and peer relationships',
    idempotent: true,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n) to resume' }),
      session: str(64, { required: true, desc: 'New session identifier' }),
      workspace: str(64, { desc: 'Hashed workspace directory identifier' }),
      git_common_dir: str(64, { desc: 'Hashed git common-dir identifier' }),
      is_worktree: bool({ desc: 'Whether checkout is a linked worktree' }),
      branch: str(200, { desc: 'Current branch' }),
      base_commit: str(64, { desc: 'Base commit SHA' }),
      lease_seconds: num({ min: 5, max: 21600, desc: 'Optional heartbeat lease TTL' }),
      note: str(500, { desc: 'Handoff / resume reason' }),
      client_request_id: str(128, { desc: 'Idempotency key for safe retries' }),
    },
  },
  task_directive: {
    summary: 'Attach a soft control directive (ABORT, REBASE_NOW, YIELD, NOTE) to an open task',
    idempotent: false,
    fields: {
      task: str(20, { required: true, desc: 'Target task ID' }),
      kind: str(20, { required: true, enumValues: DIRECTIVE_KINDS, desc: 'Directive kind' }),
      message: str(500, { desc: 'Human-readable directive detail' }),
    },
  },
  events_poll: {
    summary: 'Fetch monotonic project event stream since a cursor for incremental UI/daemon sync',
    idempotent: false,
    fields: {
      since_event_id: num({ min: 0, desc: 'Return events with id > since_event_id' }),
      limit: num({ min: 1, max: 200, desc: 'Maximum number of events to return' }),
    },
  },
  decide: {
    summary: 'Record a binding user decision with deterministic A.U.D.N. lifecycle, 4-layer scope, and git anchor',
    idempotent: true,
    fields: {
      quote: str(2000, { required: true, desc: 'Verbatim user decision quote' }),
      about: str(120, { desc: 'Topic label' }),
      paths: strArr(20, 200, { desc: 'Relevant path globs' }),
      scope: str(20, { enumValues: SPEC_SCOPES, desc: 'Hierarchy scope: org, project, path, or task' }),
      authority: str(20, { enumValues: SPEC_AUTHORITIES, desc: 'Authority level: user_binding, contract, agent_proposal, preference' }),
      updates: str(20, { desc: 'Earlier decision ID (D-n) being refined/expanded (A.U.D.N. UPDATE)' }),
      replaces: str(20, { desc: 'Earlier decision ID (D-n) being superseded (A.U.D.N. SUPERSEDE)' }),
      confirms: str(80, { desc: 'Candidate rule ID (R-n) or check@v being confirmed' }),
      anchor_commit: str(64, { desc: 'Git HEAD commit SHA when decision was anchored' }),
      anchor_files: { type: 'array', maxItems: 20, items: { type: 'object' }, description: 'Concrete file SHA-256 anchors for git-bound staleness detection' },
      session: str(64, { desc: 'Session identifier' }),
      client_request_id: str(128, { desc: 'Idempotency key for safe retries' }),
    },
  },
  contract: {
    summary: 'Register a binding interface contract with scope and git-bound anchors',
    idempotent: false,
    fields: {
      text: str(1500, { required: true, desc: 'Binding interface contract text' }),
      paths: strArr(20, 200, { required: true, desc: 'Path globs governed by this contract' }),
      scope: str(20, { enumValues: SPEC_SCOPES, desc: 'Hierarchy scope: org, project, path, or task' }),
      replaces: str(20, { desc: 'Earlier contract ID (R-n) being replaced' }),
      anchor_commit: str(64, { desc: 'Git HEAD commit SHA when contract was anchored' }),
      anchor_files: { type: 'array', maxItems: 20, items: { type: 'object' }, description: 'Concrete file SHA-256 anchors for staleness detection' },
    },
  },
  graph_impact: {
    summary: 'Query 1-2 hop dependency graph impact (coupled tasks, symbols, decisions, contracts, checks)',
    idempotent: false,
    fields: {
      paths: strArr(40, 300, { desc: 'Target file paths to trace impact from' }),
      symbols: strArr(40, 160, { desc: 'Target symbol names to trace impact from' }),
      hops: num({ min: 1, max: 2, desc: 'Traversal depth (1 or 2 hops)' }),
    },
  },
  task_clarify: {
    summary: 'Run deterministic pre-work ambiguity probe against active project/org specs',
    idempotent: false,
    fields: {
      requirement: str(8000, { required: true, desc: 'Requirement text to check for underspecified dimensions' }),
      paths: strArr(40, 300, { desc: 'Optional planned paths for scoped decision lookup' }),
    },
  },
  accept_add: {
    summary: 'Register a peer-authored red-first black-box acceptance test for another task',
    idempotent: false,
    fields: {
      task: str(20, { required: true, desc: 'Author task ID (T-n)' }),
      for: str(20, { required: true, desc: 'Target task ID (T-n) being verified' }),
      criterion: str(500, { required: true, desc: 'What behavior/edge case this acceptance test verifies' }),
      run: str(1000, { required: true, desc: 'Portable repo-relative test command' }),
      files: { type: 'array', maxItems: 20, items: { type: 'object' }, required: true, description: 'Test files with content & sha256' },
      red: obj({ desc: 'Red-first execution result on current unimplemented code' }),
    },
  },
  accept_list: {
    summary: 'List active acceptance checks to run for a task and pending test-authoring requests',
    idempotent: false,
    fields: {
      task: str(20, { required: true, desc: 'Task ID (T-n)' }),
    },
  },
  accept_dispute: {
    summary: 'Dispute an active acceptance check that contradicts the requirement text',
    idempotent: false,
    fields: {
      check: str(20, { required: true, desc: 'Acceptance check ID (A-n)' }),
      why: str(1000, { required: true, desc: 'Exact words of requirement that the check contradicts' }),
    },
  },
  accept_withdraw: {
    summary: 'Withdraw an acceptance check authored by you',
    idempotent: false,
    fields: {
      check: str(20, { required: true, desc: 'Acceptance check ID (A-n)' }),
      why: str(1000, { required: true, desc: 'Reason for withdrawal' }),
    },
  },
});

export function validateActionPayload(action, body) {
  const schema = ACTION_SCHEMAS[action];
  if (!schema) return null; // Legacy/unlisted v24 actions are validated by store directly.
  if (body === null || typeof body !== 'object' || Array.isArray(body)) {
    return { code: 'INVALID_BODY', status: 400, detail: 'Request body must be a JSON object.' };
  }
  for (const [key, spec] of Object.entries(schema.fields)) {
    const val = body[key];
    if (val === undefined || val === null) {
      if (spec.required) return { code: 'MISSING_' + key.toUpperCase(), status: 400 };
      continue;
    }
    if (spec.type === 'string') {
      if (typeof val !== 'string') return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      if (spec.enum && !spec.enum.includes(val)) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400, detail: `Expected one of: ${spec.enum.join(', ')}` };
      }
    } else if (spec.type === 'number') {
      if (typeof val !== 'number' || !Number.isFinite(val)) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      }
      if (spec.minimum !== undefined && val < spec.minimum) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      }
      if (spec.maximum !== undefined && val > spec.maximum) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      }
    } else if (spec.type === 'boolean') {
      if (typeof val !== 'boolean') return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
    } else if (spec.type === 'array') {
      if (!Array.isArray(val) || val.length > spec.maxItems) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      }
      const itemType = spec.items?.type ?? 'string';
      for (const item of val) {
        if (itemType === 'object') {
          if (item === null || typeof item !== 'object' || Array.isArray(item)) {
            return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
          }
        } else if (typeof item !== itemType) {
          return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
        }
      }
    } else if (spec.type === 'object') {
      if (typeof val !== 'object' || Array.isArray(val)) {
        return { code: 'INVALID_' + key.toUpperCase(), status: 400 };
      }
    }
  }
  return null;
}

export function contractDigest() {
  return createHash('sha256')
    .update(JSON.stringify({ version: CONTRACT_VERSION, actions: ACTION_SCHEMAS, statuses: TASK_STATUSES, directives: DIRECTIVE_KINDS }))
    .digest('hex');
}
