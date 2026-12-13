from enum import StrEnum


class Section(StrEnum):
    """DOU sections as INLABS names its ZIP files. The E suffix marks extra editions."""

    DO1 = "DO1"
    DO2 = "DO2"
    DO3 = "DO3"
    DO1E = "DO1E"
    DO2E = "DO2E"
    DO3E = "DO3E"
