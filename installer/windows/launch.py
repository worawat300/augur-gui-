"""Entry point for the frozen Windows app (PyInstaller can't start from a package's __main__)."""
from smartphylo_build.app import main

main()
