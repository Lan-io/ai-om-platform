"""Device registration workbook (inventory + optional day data). No model."""

from aion.registration.assemble import COLUMNS, RegistrationRow, assemble_rows
from aion.registration.cli import generate_registration, main
from aion.registration.xlsx import write_registration_xlsx

__all__ = [
    "COLUMNS",
    "RegistrationRow",
    "assemble_rows",
    "generate_registration",
    "main",
    "write_registration_xlsx",
]
