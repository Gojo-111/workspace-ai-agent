# backend/app/agent/limits.py
"""Hard limits on a single run, see ARCHITECTURE.md section 11."""

# Tool calls allowed in one run, whatever they are
MAX_ITERATIONS = 10

# Times the agent may correct a tool call that had invalid arguments
MAX_VALIDATION_RETRIES = 2
