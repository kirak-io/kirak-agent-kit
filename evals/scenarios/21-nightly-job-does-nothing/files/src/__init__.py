from src import hooks, tasks


def register(kirak):
    """main.py passes this to create_kirak_app(on_kirak_ready=...)."""
    hooks.register(kirak)
    tasks.register(kirak)
