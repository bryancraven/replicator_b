"""Sphinx configuration. Importing this file does not run a simulation."""

project = "Self-replicating factory"
extensions = ["sphinx.ext.autodoc"]
autodoc_mock_imports = []
exclude_patterns = ["_build", "replication-assessment-and-plan.md"]
html_theme = "alabaster"
