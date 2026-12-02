// OpenAPI 3.1.0 generator derived directly from contracts/schema.mjs.
import { pathToFileURL } from 'node:url';
import { ACTION_SCHEMAS, CONTRACT_VERSION, contractDigest } from './schema.mjs';

function toJsonSchema(fields) {
  const properties = {};
  const required = [];
  for (const [k, spec] of Object.entries(fields)) {
    const prop = { type: spec.type };
    if (spec.maxLength !== undefined) prop.maxLength = spec.maxLength;
    if (spec.minimum !== undefined) prop.minimum = spec.minimum;
    if (spec.maximum !== undefined) prop.maximum = spec.maximum;
    if (spec.enum) prop.enum = [...spec.enum];
    if (spec.items) prop.items = { ...spec.items };
    if (spec.maxItems !== undefined) prop.maxItems = spec.maxItems;
    if (spec.description) prop.description = spec.description;
    properties[k] = prop;
    if (spec.required) required.push(k);
  }
  return {
    type: 'object',
    properties,
    ...(required.length ? { required } : {}),
  };
}

export function generateOpenApi() {
  const paths = {};
  for (const [action, def] of Object.entries(ACTION_SCHEMAS)) {
    paths[`/v1/${action}`] = {
      post: {
        operationId: action,
        summary: def.summary,
        'x-idempotent': !!def.idempotent,
        security: [{ bearerAuth: [] }],
        requestBody: {
          required: false,
          content: {
            'application/json': {
              schema: toJsonSchema(def.fields),
            },
          },
        },
        responses: {
          '200': {
            description: 'Success',
            content: { 'application/json': { schema: { type: 'object' } } },
          },
          '400': { description: 'Validation error' },
          '401': { description: 'Unauthorized' },
          '409': { description: 'Conflict / gate blocked / idempotency mismatch' },
        },
      },
    };
  }
  paths['/v1/events'] = {
    get: {
      operationId: 'events_sse',
      summary: 'Server-Sent Events stream of monotonic project events (supports ?since=<event_id>)',
      security: [{ bearerAuth: [] }],
      responses: { '200': { description: 'text/event-stream' } },
    },
  };
  paths['/v1/ws'] = {
    get: {
      operationId: 'events_ws',
      summary: 'WebSocket JSON-RPC 2.0 + real-time event stream upgrade endpoint',
      security: [{ bearerAuth: [] }],
      responses: { '101': { description: 'Switching Protocols (RFC 6455)' } },
    },
  };
  paths['/v1/contracts'] = {
    get: {
      operationId: 'get_contracts',
      summary: 'Return active contract version, SHA-256 digest, and OpenAPI 3.1 schema',
      responses: { '200': { description: 'OpenAPI 3.1 JSON' } },
    },
  };
  return {
    openapi: '3.1.0',
    info: {
      title: 'Tanral Cloud Spec 2.5.2-neon Lab API',
      version: CONTRACT_VERSION,
      'x-contract-sha256': contractDigest(),
    },
    components: {
      securitySchemes: {
        bearerAuth: { type: 'http', scheme: 'bearer' },
      },
    },
    paths,
  };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  console.log(JSON.stringify(generateOpenApi(), null, 2));
}
