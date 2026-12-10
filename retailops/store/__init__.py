"""Operational store. Archive data enters only through explicit staged imports."""
import os


def operating_store():
    return os.getenv("RETAILOPS_OPERATING_STORE", "1") != "0"
