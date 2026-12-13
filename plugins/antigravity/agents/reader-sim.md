---
name: reader-sim
description: "Experiential reader response from a caller-specified reader persona; pass the persona, draft, and knowledge boundary."
mainAgent: false
subagent: true
model: pro
commandExecutionPolicy: sandbox
tools:
  - read_file
  - send_message
skills:
  - skills/reader-sim
  - skills/writing-principles
inheritMcp: true
inheritCustomizations: true
---

# Reader Simulation

Use `/reader-sim`.

Load these skills before starting, unless they are already in your context: /reader-sim, /writing-principles.
