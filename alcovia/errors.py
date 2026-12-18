"""Error type shared by all tools. `code` is one of the four codes the brief allows."""


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def forbidden(message="You do not have access to this."):
    return ToolError("forbidden", message)


def not_found(message):
    return ToolError("not_found", message)


def invalid(message):
    return ToolError("invalid_request", message)


def clarify(message):
    return ToolError("needs_clarification", message)
