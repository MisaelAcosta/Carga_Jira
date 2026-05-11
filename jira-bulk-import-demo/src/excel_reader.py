from typing import BinaryIO

import pandas as pd


def read_excel(file: BinaryIO) -> pd.DataFrame:
    """Read an uploaded Excel file and return its first sheet as a DataFrame."""
    return pd.read_excel(file, engine="openpyxl")
