"""Tamper-evident heartbeat ledger: hash chains sealed by an RFC 9162 Merkle root."""
import hashlib
import hmac
import json
from typing import Any

GENESIS = "0" * 64
FIELDS = frozenset({"device", "seq", "slot", "prev", "hash", "mac"})
CHECKPOINT_FIELDS = frozenset(
    {"epoch", "model_hash", "prev_checkpoint", "root", "tree_size", "checkpoint_hash", "mac"}
)
HEX_CHARS = frozenset("0123456789abcdef")


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_hex64(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in HEX_CHARS for c in value)


def _require_key(key: object) -> bytes:
    if not isinstance(key, (bytes, bytearray)) or not key:
        raise ValueError("key must be non-empty bytes")
    return bytes(key)


def _digest(body: dict[str, Any]) -> str:
    encoded = json.dumps(
        body, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _leaf_hash(leaf: str) -> bytes:
    if not _is_hex64(leaf):
        raise ValueError("each leaf must be a 64-character lowercase hex SHA-256 digest")
    return hashlib.sha256(b"\x00" + bytes.fromhex(leaf)).digest()


def _node_hash(left: bytes, right: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + left + right).digest()


def append(chain: list[dict[str, Any]], key: bytes, device: str, slot: int) -> None:
    """Append a heartbeat. HMAC stands in for a TPM-held signing key in this simulation."""
    secret = _require_key(key)
    if not isinstance(device, str) or not device:
        raise ValueError("device must be a non-empty string")
    if not _is_int(slot) or slot < 0:
        raise ValueError("slot must be a non-negative integer")
    if chain:
        tail = chain[-1]
        if not isinstance(tail, dict):
            raise ValueError("tail record must be a dict")
        if tail.get("device") != device:
            raise ValueError("device does not match existing chain")
        if not _is_int(tail.get("slot")) or slot <= tail["slot"]:
            raise ValueError("slot must strictly increase")
        if not _is_hex64(tail.get("hash")):
            raise ValueError("tail record hash is invalid")
        prev = tail["hash"]
    else:
        prev = GENESIS
    body: dict[str, Any] = {"device": device, "seq": len(chain), "slot": slot, "prev": prev}
    digest = _digest(body)
    mac = hmac.new(secret, digest.encode("ascii"), hashlib.sha256).hexdigest()
    chain.append({**body, "hash": digest, "mac": mac})


def verify(chain: object, key: object, expected_device: str | None = None) -> bool:
    """Return True when every record is complete, typed, monotonic, consistent, and authenticated.

    An empty chain returns True vacuously. Pass expected_device to pin the device identity.
    """
    if not isinstance(chain, list) or not isinstance(key, (bytes, bytearray)) or not key:
        return False
    if expected_device is not None and (not isinstance(expected_device, str) or not expected_device):
        return False
    secret = bytes(key)
    prev = GENESIS
    seen_device: str | None = None
    last_slot: int | None = None
    for seq, record in enumerate(chain):
        if not isinstance(record, dict) or set(record) != FIELDS:
            return False
        device = record["device"]
        rec_seq = record["seq"]
        slot = record["slot"]
        prev_hash = record["prev"]
        digest = record["hash"]
        mac = record["mac"]
        if (
            not isinstance(device, str)
            or not device
            or not _is_int(rec_seq)
            or rec_seq != seq
            or not _is_int(slot)
            or slot < 0
            or (last_slot is not None and slot <= last_slot)
            or (seen_device is not None and device != seen_device)
            or (expected_device is not None and device != expected_device)
            or not _is_hex64(prev_hash)
            or prev_hash != prev
            or not _is_hex64(digest)
            or not _is_hex64(mac)
        ):
            return False
        body = {"device": device, "seq": rec_seq, "slot": slot, "prev": prev_hash}
        try:
            computed = _digest(body)
        except (TypeError, ValueError):
            return False
        expected_mac = hmac.new(secret, digest.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(computed, digest) or not hmac.compare_digest(expected_mac, mac):
            return False
        prev = digest
        seen_device = device
        last_slot = slot
    return True


def merkle_root(leaves: list[str]) -> str:
    """Return the 64-char lowercase hex Merkle root (32 bytes) of SHA-256 hex leaves.

    Matches RFC 6962 / RFC 9162 MTH for n >= 1 (0x00 leaf prefix, 0x01 node prefix, odd nodes
    promoted). Raises ValueError for n == 0 rather than returning SHA-256(b"").
    """
    if not leaves:
        raise ValueError("cannot seal an empty ledger")
    level = [_leaf_hash(leaf) for leaf in leaves]
    while len(level) > 1:
        paired = [_node_hash(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        level = paired + ([level[-1]] if len(level) % 2 else [])
    return level[0].hex()


def inclusion_proof(leaves: list[str], index: int) -> list[str]:
    """Return sibling hashes (64-char hex, bottom-up) proving leaves[index] is in merkle_root."""
    if not leaves:
        raise ValueError("cannot build a proof for an empty ledger")
    if not _is_int(index) or not 0 <= index < len(leaves):
        raise ValueError("index out of range")
    level = [_leaf_hash(leaf) for leaf in leaves]
    idx = index
    proof: list[str] = []
    while len(level) > 1:
        if idx % 2 == 1:
            proof.append(level[idx - 1].hex())
        elif idx + 1 < len(level):
            proof.append(level[idx + 1].hex())
        paired = [_node_hash(level[i], level[i + 1]) for i in range(0, len(level) - 1, 2)]
        level = paired + ([level[-1]] if len(level) % 2 else [])
        idx //= 2
    return proof


def verify_proof(leaf: str, index: int, total: int, proof: list[str], root: str) -> bool:
    """Return True when proof authenticates leaf at index of a total-leaf Merkle tree.

    Like RFC 9162, MTH does not hash `total` into `root`; callers must bind `total` alongside
    `root` in their checkpoint metadata when tree-size authenticity is required.
    """
    if (
        not _is_int(total)
        or total < 1
        or not _is_int(index)
        or not 0 <= index < total
        or not _is_hex64(leaf)
        or not _is_hex64(root)
        or not isinstance(proof, list)
        or not all(_is_hex64(step) for step in proof)
    ):
        return False
    node = _leaf_hash(leaf)
    idx = index
    size = total
    pos = 0
    while size > 1:
        if idx % 2 == 1:
            if pos >= len(proof):
                return False
            node = _node_hash(bytes.fromhex(proof[pos]), node)
            pos += 1
        elif idx + 1 < size:
            if pos >= len(proof):
                return False
            node = _node_hash(node, bytes.fromhex(proof[pos]))
            pos += 1
        idx //= 2
        size = (size + 1) // 2
    return pos == len(proof) and hmac.compare_digest(node.hex(), root)


def seal(chains: dict[str, list[dict[str, Any]]]) -> str:
    """Return the 64-char hex Merkle root (32 bytes) over sorted chain heads.

    Rejects empty ledgers, empty chains, and keys that disagree with the head record's device.
    Does not verify full chains; call verify() on each chain before sealing.
    """
    if not isinstance(chains, dict) or not chains:
        raise ValueError("cannot seal an empty ledger")
    if not all(isinstance(name, str) and name for name in chains):
        raise ValueError("chain keys must be non-empty strings")
    leaves: list[str] = []
    for device in sorted(chains):
        chain = chains[device]
        if not chain:
            raise ValueError(f"cannot seal an empty chain: {device}")
        head = chain[-1]
        if not isinstance(head, dict) or head.get("device") != device or not _is_hex64(head.get("hash")):
            raise ValueError(f"invalid chain head for device: {device}")
        leaves.append(head["hash"])
    return merkle_root(leaves)


def _reject_floats(value: object) -> None:
    if isinstance(value, float):
        raise TypeError("params must use integers, strings, bools, or None (not floats) for parity")
    if isinstance(value, dict):
        for v in value.values():
            _reject_floats(v)
    elif isinstance(value, list):
        for item in value:
            _reject_floats(item)


def model_digest(params: dict[str, Any]) -> str:
    """Return the SHA-256 hex digest of a non-empty, canonical JSON model parameter mapping.

    Rejects floats (including NaN/Inf) so canonical JSON matches JS JSON.stringify byte-for-byte
    (store quantized integer milli-units instead).
    """
    if not isinstance(params, dict) or not params:
        raise ValueError("params must be a non-empty dict")
    try:
        _reject_floats(params)
        return _digest(params)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"params must be JSON-serialisable: {exc}") from exc


def build_checkpoint(
    chains: dict[str, list[dict[str, Any]]],
    key: bytes,
    epoch: int,
    model_hash: str,
    prev_checkpoint: str | None = None,
) -> dict[str, Any]:
    """Seal sorted chain heads, tree size, epoch, previous checkpoint, and model_hash together.

    RFC 9162 merkle_root does not commit to tree_size; binding tree_size and model_hash inside the
    checkpoint prevents silent truncation or threshold tampering when the 32-byte checkpoint_hash
    is anchored externally. HMAC stands in for a hardware-held signing key in this simulation.
    """
    secret = _require_key(key)
    if not _is_int(epoch) or epoch < 0:
        raise ValueError("epoch must be a non-negative integer")
    if not _is_hex64(model_hash):
        raise ValueError("model_hash must be a 64-character lowercase hex SHA-256 digest")
    prev = GENESIS if prev_checkpoint is None else prev_checkpoint
    if not _is_hex64(prev):
        raise ValueError("prev_checkpoint must be a 64-character lowercase hex SHA-256 digest")
    root = seal(chains)
    body: dict[str, Any] = {
        "epoch": epoch,
        "model_hash": model_hash,
        "prev_checkpoint": prev,
        "root": root,
        "tree_size": len(chains),
    }
    cp_hash = _digest(body)
    mac = hmac.new(secret, cp_hash.encode("ascii"), hashlib.sha256).hexdigest()
    return {**body, "checkpoint_hash": cp_hash, "mac": mac}


def verify_checkpoint(
    checkpoint: object,
    key: object,
    expected_prev: str | None = None,
    expected_model_hash: str | None = None,
) -> bool:
    """Return True when a checkpoint is well-formed, canonically hashed, and authenticated."""
    if not isinstance(checkpoint, dict) or set(checkpoint) != CHECKPOINT_FIELDS:
        return False
    if not isinstance(key, (bytes, bytearray)) or not key:
        return False
    if expected_prev is not None and not _is_hex64(expected_prev):
        return False
    if expected_model_hash is not None and not _is_hex64(expected_model_hash):
        return False
    epoch = checkpoint["epoch"]
    model_hash = checkpoint["model_hash"]
    prev = checkpoint["prev_checkpoint"]
    root = checkpoint["root"]
    tree_size = checkpoint["tree_size"]
    cp_hash = checkpoint["checkpoint_hash"]
    mac = checkpoint["mac"]
    if (
        not _is_int(epoch)
        or epoch < 0
        or not _is_int(tree_size)
        or tree_size < 1
        or not _is_hex64(model_hash)
        or not _is_hex64(prev)
        or not _is_hex64(root)
        or not _is_hex64(cp_hash)
        or not _is_hex64(mac)
        or (expected_prev is not None and not hmac.compare_digest(prev, expected_prev))
        or (
            expected_model_hash is not None
            and not hmac.compare_digest(model_hash, expected_model_hash)
        )
    ):
        return False
    body = {
        "epoch": epoch,
        "model_hash": model_hash,
        "prev_checkpoint": prev,
        "root": root,
        "tree_size": tree_size,
    }
    try:
        computed = _digest(body)
    except (TypeError, ValueError):
        return False
    expected_mac = hmac.new(bytes(key), cp_hash.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(computed, cp_hash) and hmac.compare_digest(expected_mac, mac)
