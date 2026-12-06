# Finding Admission

Report a finding only when it passes every test below. Drop a candidate that fails one test.

- **Real.** The defect is reachable in the post-change HEAD. A preference or theoretical hardening is no defect.
- **Grounded.** The evidence quotes code read at the cited line. Never infer content from a name, a summary, or
  lifecycle context.
- **Classified.** The section 2 class covers the cited content. Never stretch a class to fit an observation.
- **Actionable.** The fix names the exact change at the cited location.
- **Distinct.** One root cause at one location yields one finding.
- Documentation wording and layout never form a finding.
