"""Collection profiles (command sets)."""

from aion.profiles.basic import (
    SUPPORTED_BASIC_VENDORS,
    get_basic_commands,
    supports_basic_profile,
)
from aion.profiles.standard import (
    SUPPORTED_STANDARD_VENDORS,
    get_standard_commands,
    supports_standard_profile,
)

__all__ = [
    "SUPPORTED_BASIC_VENDORS",
    "SUPPORTED_STANDARD_VENDORS",
    "get_basic_commands",
    "get_standard_commands",
    "supports_basic_profile",
    "supports_standard_profile",
]
