"""Decode the single response shared by packaged and managed Argos workers."""
import json


def decode_worker_reply(output):
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        # C/C++ dependencies can write diagnostics to fd 1, bypassing Python's
        # redirect_stdout. All released workers emit one compact JSON object.
        replies = [line.lstrip() for line in output.splitlines() if line.lstrip().startswith('{')]
        if len(replies) != 1:
            raise
        payload = json.loads(replies[0])
        if not isinstance(payload, dict) or not isinstance(payload.get('error'), str):
            raise ValueError('Missing Argos protocol status')
    if not isinstance(payload, dict):
        raise ValueError('Argos worker reply must be a response object')
    return payload
