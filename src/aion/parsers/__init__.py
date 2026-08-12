"""Vendor-specific parsers."""

from aion.parsers.h3c_basic import parse_h3c_basic
from aion.parsers.huawei_basic import parse_huawei_basic

__all__ = ["parse_huawei_basic", "parse_h3c_basic"]
