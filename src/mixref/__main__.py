"""Support python -m mixref as an alternative to the installed command."""
from .cli import main
raise SystemExit(main())
