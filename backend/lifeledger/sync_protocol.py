"""Central compatibility constants for LifeLedger own-device synchronization."""

from importlib.metadata import PackageNotFoundError, version

PROTOCOL_MIN = 1
PROTOCOL_MAX = 1
PROTOCOL_FEATURES = (
    "causal-patient-v1",
    "document-transfer-v1",
    "device-management-v1",
    "targeted-chat-v1",
)

try:
    APP_VERSION = version("lifeledger-offline-api")
except PackageNotFoundError:
    APP_VERSION = "0.1.0"


def compatibility(
    peer_min: int, peer_max: int, peer_features: list[str] | tuple[str, ...] | None = None,
) -> str:
    if (
        type(peer_min) is not int
        or type(peer_max) is not int
        or peer_min > peer_max
        or peer_max < PROTOCOL_MIN
        or peer_min > PROTOCOL_MAX
    ):
        return "incompatible"
    if peer_features is not None and not set(PROTOCOL_FEATURES).issubset(peer_features):
        return "incompatible"
    return "compatible" if peer_min == peer_max == PROTOCOL_MIN == PROTOCOL_MAX else "warning"


def local_manifest() -> dict:
    return {
        "app_version": APP_VERSION,
        "protocol_min": PROTOCOL_MIN,
        "protocol_max": PROTOCOL_MAX,
        "features": list(PROTOCOL_FEATURES),
    }
