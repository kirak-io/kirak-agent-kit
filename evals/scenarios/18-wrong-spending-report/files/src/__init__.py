from src import hooks, reports


def register(kirak):
    """main.py passes this to create_kirak_app(on_kirak_ready=...)."""
    hooks.register(kirak)
    reports.register(kirak)
