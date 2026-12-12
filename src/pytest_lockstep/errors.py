"""Typed errors. Each carries the exit code of SPEC §4.9."""


class LockstepError(Exception):
    """Base class for every error Lockstep reports to the user."""

    exit_code = 4


class UsageError(LockstepError):
    """A usage or configuration error."""

    exit_code = 2


class GitError(LockstepError):
    """A git or environment error: not a repository, a bad ref, git missing."""

    exit_code = 3


class InternalError(LockstepError):
    """A bug in Lockstep, or the demo didn't reproduce."""

    exit_code = 4
