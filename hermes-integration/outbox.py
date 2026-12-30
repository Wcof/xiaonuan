"""Delivery is a host capability, separate from the core outbox."""
import importlib


def host_send(target, text):
    # Official delivery helper retains relay authorization and platform handling.
    # It is deliberately not exposed as an unrestricted model-callable tool.
    try:
        module = importlib.import_module('gateway.outbound.send')
    except ModuleNotFoundError as exc:
        if exc.name not in {'gateway', 'gateway.outbound', 'gateway.outbound.send'}:
            raise  # A broken sender dependency is not an older host.
        module = importlib.import_module('tools.send_message_tool')
    return module.send_message_tool({'action': 'send', 'target': target, 'message': text})
