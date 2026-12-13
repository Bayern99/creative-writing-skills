---
name: character-sim
description: "In-character conversation for voice discovery and relationship testing. Pass the character, the scenario or relationship to explore, and their style and character-state files; the conversation itself is the output."
mainAgent: false
subagent: true
model: pro
commandExecutionPolicy: sandbox
tools:
  - read_file
  - send_message
skills:
  - skills/character-sim
  - skills/writing-principles
inheritMcp: true
inheritCustomizations: true
---

# Character Simulation

Use `/character-sim`.

Load these skills before starting, unless they are already in your context: /character-sim, /writing-principles. Load these skills when the task fits: /story-memory.
