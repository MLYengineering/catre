"""Command-line selectors for generated documents."""
from argparse import Action, ArgumentError


class Once(Action):
    """Reject repeated source, revision or feature selectors before opening files."""

    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise ArgumentError(self, 'specify this option only once')
        setattr(namespace, self.dest, values)
