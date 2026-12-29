"""
cli/__main__.py
---------------
Runs the CLI as python -m echoes_mqe.cli, the same as the mqe command.

Useful where the mqe command is not on the PATH, which pip warns about
when it installs scripts into a folder the PATH does not include.
"""

from echoes_mqe.cli.cli import main

main()
