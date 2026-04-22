import functools
import time


def simple_cache(timeout=300):
    def decorator(func):
        cache = {}

        @functools.wraps(func)
        def wrapper(*args):
            if args in cache:
                value, timestamp = cache[args]
                if time.time() - timestamp < timeout:
                    return value

            result = func(*args)
            cache[args] = (result, time.time())
            return result

        return wrapper
    return decorator