"""Research mode is the default. Demo credentials only work in mock mode."""
import os


def demo():
    return os.getenv("SPLITLINK_PROFILE", "research") == "demo" and os.getenv("PAYPAL_MODE", "mock") == "mock"


def require_seed():
    seed = os.getenv("SPLITLINK_MERCHANT_KEY_SEED", "")
    if len(seed.encode()) < 32:
        raise RuntimeError("Set a private SPLITLINK_MERCHANT_KEY_SEED of at least 32 bytes")
    return seed
