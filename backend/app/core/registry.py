from importlib import import_module

from app.core.db import Base

for module in (
    "projects",
    "assets",
    "jobs",
    "clipping",
    "editor",
    "explore",
    "templates",
    "settings",
    "providers",
):
    import_module(f"app.modules.{module}.public")
metadata = Base.metadata
