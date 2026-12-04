"""Errors raised while compiling or running a pipeline."""


class PipelineError(Exception):
    """A failure attributable to one step (or to the run as a whole)."""

    def __init__(self, message: str, step_id: str | None = None) -> None:
        self.message = message
        self.step_id = step_id
        super().__init__(f"step '{step_id}': {message}" if step_id else message)
