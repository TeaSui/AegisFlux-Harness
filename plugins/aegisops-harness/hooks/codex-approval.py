#!/usr/bin/env python3
"""Event: Codex UserPromptSubmit.
Inputs: User prompt, working directory, session ID and PLUGIN_DATA.
Decision: Record an explicit $approve prompt or invalidate the previous intent.
Failure: Refuse malformed approvals or unavailable storage.
Limits: Local intents require trusted hooks and independent protected-branch review.
"""
import sys

from approval import main


if __name__ == '__main__':
    sys.exit(main())
