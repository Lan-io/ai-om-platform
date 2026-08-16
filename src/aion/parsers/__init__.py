"""Vendor-specific parsers."""

from aion.parsers.dptech_basic import parse_dptech_basic
from aion.parsers.h3c_basic import parse_h3c_basic
from aion.parsers.huawei_basic import parse_huawei_basic
from aion.parsers.dptech_standard import parse_dptech_standard
from aion.parsers.h3c_standard import parse_h3c_standard
from aion.parsers.huawei_standard import parse_huawei_standard

__all__ = [
    "parse_huawei_basic",
    "parse_h3c_basic",
    "parse_dptech_basic",
    "parse_huawei_standard",
    "parse_h3c_standard",
    "parse_dptech_standard",
]