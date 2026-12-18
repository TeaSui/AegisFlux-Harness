# When the spec is wrong during execute

## Use when

Only with the user's agreement, for a criterion that cannot hold or a constraint the code contradicts.

## Guidance

1. `aidlc advance <f> proposed --back --reason "<why>"`. It clears both approvals and unticks the spec's acceptance criteria; the task checks stay ticked.
2. Amend spec.md and get it approved (`specify` step 5).
3. Re-plan with the `plan` skill; done tasks stay done.
4. Say in the next task's commit message that the spec was amended and why, then build on.

## Verification

Before resuming, confirm the amended spec and plan have fresh approvals and completed tasks retain their checks.
