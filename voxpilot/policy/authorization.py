from voxpilot.desk import Conflict


def require_final(final):
    if final is not True:
        raise Conflict("Partial transcript has no permission to change a call.")
