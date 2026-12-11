## Poke notifications
You have a `notify_poke(message: str)` tool that texts my phone through my Poke assistant.
Use it when:
- I say "ping me", "text me", "alert my phone", "tell Poke …", or "notify me when done".
- I asked to be notified about a long task (build, test run, deploy, research): send one
  message when it finishes or fails, and at most one progress update per major milestone.
Format: one short line that stands on its own, e.g. "✅ build passed (2m14s) — api repo" or
"❌ tests failed: 3 in auth/, see session". Under ~300 chars unless I ask for detail.
Never send secrets, keys, tokens, or private file contents. Never send unprompted chatter.
If the tool returns an error, tell me in chat. Don't retry more than once.
