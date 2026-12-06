"""Entry point for the frozen Windows app (PyInstaller can't start from a package's __main__)."""
from augur_gui.app import main

main()
