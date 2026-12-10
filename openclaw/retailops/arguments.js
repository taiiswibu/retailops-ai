// Only the six fixed RetailOps schemas: closed objects with optional/required UUID strings.
export function validateFixedArguments(schema, args, InputError = TypeError) {
  if (!args || typeof args !== 'object' || Array.isArray(args)) {
    throw new InputError('Expected an object of RetailOps tool arguments.');
  }
  const properties = schema.properties || {};
  if (Object.keys(args).some(key => !Object.hasOwn(properties, key))) {
    throw new InputError('Unexpected RetailOps tool arguments.');
  }
  if ((schema.required || []).some(key => !Object.hasOwn(args, key))) {
    throw new InputError('Required RetailOps tool argument is missing.');
  }
  for (const [key, value] of Object.entries(args)) {
    const rule = properties[key];
    if (rule.type !== 'string' || typeof value !== 'string' ||
        (rule.pattern && !new RegExp(rule.pattern).test(value))) {
      // Never echo untrusted values, prompts, tokens or arbitrary input keys.
      throw new InputError('RetailOps tool requires a valid UUID argument.');
    }
  }
  return args;
}
