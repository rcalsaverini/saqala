"""Adapters: the mechanisms that connect saqala to Ibis and to mypy.

`ibis_runtime` implements the runtime port; `mypy_plugin` drives the typing
domain from the checker. Each is imported only by whoever needs it.
"""
