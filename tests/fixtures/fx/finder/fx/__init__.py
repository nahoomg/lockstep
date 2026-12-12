"""Installs a meta-path finder that sends fx.sub to another tree, like an editable install."""

import importlib.util
import os
import sys

_TARGET = os.path.join(os.path.dirname(__file__), "..", "..", "b", "fx", "sub.py")


class _Finder:
    @staticmethod
    def find_spec(name, path=None, target=None):
        if name == "fx.sub":
            return importlib.util.spec_from_file_location(name, os.path.abspath(_TARGET))
        return None


sys.meta_path.insert(0, _Finder())
