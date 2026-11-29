# Vibe check prompts

## Code quality

- **Detect contradictory or impossible logic.** Flag code that checks a condition after the code already violated
  it. Flag code that assumes an impossible state. Trace every execution path. Check preconditions before using a
  value. Validate ranges before any test for impossible conditions. Do not test states the code already ruled out.
- **Avoid unintended global caching.** Global variables persist across requests in Node.js and Python servers.
  Request data in module-level variables leaks between requests and causes race conditions. Keep request-specific
  data in request-scoped variables. Mark every shared cache as intentional.
- **Guard against slow regular expressions.** Nested quantifiers and ambiguous patterns cause catastrophic
  backtracking. Avoid nested quantifiers such as `(x+)+`. Avoid ambiguous patterns. Use atomic groups or possessive
  quantifiers. Rewrite complex patterns as simpler alternatives.
- **Check the divisor before division.** Division by zero crashes at runtime. Test the divisor for zero before use.
  Handle division failures. Treat a computed divisor as unsafe until a check proves it nonzero.
- **Remove unreachable dead code.** Unreachable code confuses readers and resists testing. Remove code that no control
  flow path reaches. Check code after `return`, `throw`, and `break` statements. Check unreachable conditional
  branches.
- **Avoid obvious performance drains.** Flag cost that grows with scale without need. Examples include nested loops
  with O(n^2) complexity, repeated work in loops, and hidden expensive operations. Move constant work outside loops.
  Use a string builder or a join in place of string concatenation in loops. Cache compiled regular expressions. Use
  hash lookups in place of nested loops. Batch database operations in place of N+1 queries.
- **Give each class a single responsibility.** A class that handles several concerns violates the Single
  Responsibility Principle. Split classes that mix database, HTTP, and UI concerns into focused classes.
- **Remove collection items safely.** Modification of a collection during iteration causes bugs. Use
  `iterator.remove()` or `removeIf()`. Alternatively, collect the items first and remove the collected items after the loop. Never
  modify a collection directly inside a loop over it.
- **Protect recursion with a depth limit.** Unbounded recursion risks stack overflow. Malicious input turns it into a
  denial of service vector. Recursion with an enforced depth limit and bounds checks is acceptable. Add a depth
  counter parameter and enforce it. Alternatively, replace recursion with an explicit loop or stack. For graphs,
  combine the depth limit with a visited set.

## Security

- **Assume AI tools built the codebase.** Look for patterns where convenience beats security. Focus on
  vulnerabilities common in AI-assisted development.
- **Detect injection vulnerabilities.** Never build queries, commands, or code through concatenation or
  interpolation of untrusted input. Use parameterized queries with placeholders. Use array-based command execution
  without shell interpretation. Escape arguments with vetted libraries where parameterization is impossible. Avoid
  dynamic queries and commands built from user input.
- **Avoid outdated hashing algorithms without a justification.** Practical attacks defeat MD5 and SHA-1.
  Brute force against both algorithms costs little. Both algorithms also harm maintainability. Never use MD5 or
  SHA-1 in a security-sensitive context. Use SHA-256 or
  SHA-3 for general hashing. Use bcrypt, scrypt, or Argon2 with a salt and a work factor for passwords.

## Style and maintainability

- **Handle errors in catch blocks.** An empty catch block hides the error and makes debugging difficult. Log the
  error, show user feedback, or rethrow it.
- **Keep assignments out of conditionals.** Assignment mixed with condition logic invites errors and hurts
  readability. Separate each assignment from its logical check. Confirm the conditional needs the assignment at all.
  An assignment in a conditional is usually a typo or an oversight. Move a needed assignment to its own statement
  before the check.
- **Use descriptive variable names.** Very short names obscure the role of a variable. Use descriptive names. Exempt
  the loop counters `i`, `j`, and `k` and the math variables `x` and `y`.
- **Make the purpose of each function self-evident.** Functions without clear names, documentation, or context
  resist understanding and reuse. Use descriptive verb-noun function names. Add docstrings that state the purpose.
  Add meaningful return type hints.
- **Limit large undocumented anonymous functions.** Large anonymous functions without documentation resist
  understanding and reuse. Extract complex anonymous functions into named functions with descriptive names.
  Alternatively, add a comment that states the purpose.
- **Prefer simpler equivalent code.** Needlessly verbose logic costs more to read and maintain than a simpler
  equivalent. Rewrite it in the simpler form with identical behavior. For example, return a boolean expression
  directly in place of `if cond return true else return false`. Avoid a list that always holds one element.
- **Preserve public API contracts.** A change to a public endpoint that breaks existing client requests is a
  breaking change. Accept both old and new parameter names during a transition period. Add new parameters as
  optional with defaults. Keep existing response fields alongside new ones. Prioritize backward compatibility.
- **Avoid deep nesting.** Deep nesting hurts readability. Keep nesting under four levels. Extract complex logic into
  separate functions when indentation goes deeper.
- **Keep functions concise.** Long functions resist understanding, testing, and maintenance. Split long functions
  into smaller helper functions. Aim for functions under 60 lines with fewer than ten local variables.
- **Avoid `break` in nested loops.** A `break` deep inside nested loops obscures control flow. Add an explanatory
  comment to each such `break`. Alternatively, extract the nested loops into a separate function and use `return`.
- **Favor composition over inheritance.** Deep inheritance hierarchies create tight coupling and hurt readability
  and maintenance. Use composition, dependency injection, or interfaces. Inherit only from framework base classes or
  for pure behavioral extensions without new state.
- **Keep lines at a readable length.** Long lines resist reading and navigation, especially on small screens. Break
  long lines for clarity. Aim for a maximum of 80 to 120 characters per line. Follow the context and the coding
  standards.
