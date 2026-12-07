############################################################
#  [*] decode_common — ABI decoding of the creation bundles
#
#  Pure-python decoders shared by the updown_identify
#  analysis scripts (no web3). A crypto up/down market is
#  created by an ERC-4337 bundle:
#
#    bundler EOA → EntryPoint.handleOps(PackedUserOperation[]
#      ops, beneficiary)                       0x765e827f
#    → smart account.execute(target, value, data) 0xb61d27f6
#    → CTF.prepareCondition(oracle, questionId, 2) 0xd96ee754
#
#  PackedUserOperation (EntryPoint v0.7+): sender, nonce
#  (192-bit key ‖ 64-bit sequence), initCode, callData,
#  accountGasLimits, preVerificationGas, gasFees,
#  paymasterAndData, signature.
############################################################


HANDLE_OPS = "765e827f"
EXECUTE = "b61d27f6"
PREPARE_CONDITION = "d96ee754"








############################################################
# _word / _dyn
############################################################
#
# The 32-byte big-endian word at byte offset `off`, and the
# dynamic `bytes` whose length word sits at `off`.
#
# Used by:
#   - decode_handle_ops (below)
############################################################

def _word(b, off):
    return int.from_bytes(b[off:off + 32], "big")


def _dyn(b, off):
    n = _word(b, off)
    return b[off + 32:off + 32 + n]








############################################################
# decode_handle_ops
############################################################
#
# handleOps calldata (0x-hex) → list of userOp dicts in
# bundle order: sender, nonce_key (hex), nonce_seq,
# pvg (preVerificationGas), call_gas / verif_gas (from
# accountGasLimits), max_priority / max_fee (from gasFees),
# paymaster, sig_len, and — when the op is execute() of a
# prepareCondition — the target, oracle, question_id and
# slot count. None for any other selector.
#
# Used by:
#   - 04_creation_features.py
############################################################

def decode_handle_ops(calldata):
    b = bytes.fromhex(calldata[2:])
    if b[:4].hex() != HANDLE_OPS:
        return None
    a = b[4:]
    ops_off = _word(a, 0)
    n = _word(a, ops_off)
    base = ops_off + 32
    ops = []
    for i in range(n):
        o = base + _word(a, base + 32 * i)
        nonce = _word(a, o + 32)
        agl = a[o + 128:o + 160]
        gas_fees = a[o + 192:o + 224]
        paymaster_data = _dyn(a, o + _word(a, o + 224))
        call = _dyn(a, o + _word(a, o + 96))
        op = {
            "sender": "0x" + a[o + 12:o + 32].hex(),
            "nonce_key": format(nonce >> 64, "048x"),
            "nonce_seq": nonce & ((1 << 64) - 1),
            "init_len": len(_dyn(a, o + _word(a, o + 64))),
            "verif_gas": int.from_bytes(agl[:16], "big"),
            "call_gas": int.from_bytes(agl[16:], "big"),
            "pvg": _word(a, o + 160),
            "max_priority": int.from_bytes(gas_fees[:16], "big"),
            "max_fee": int.from_bytes(gas_fees[16:], "big"),
            "paymaster": "0x" + paymaster_data[:20].hex() if paymaster_data else "",
            "sig_len": len(_dyn(a, o + _word(a, o + 256))),
            "call_selector": call[:4].hex(),
            "target": None, "oracle": None, "question_id": None, "slots": None,
        }


        # STEP 1: unwrap execute(target, value, data) →
        # prepareCondition(oracle, questionId, slots)
        # =============================================
        if call[:4].hex() == EXECUTE:
            c = call[4:]
            inner = _dyn(c, _word(c, 64))
            op["target"] = "0x" + c[12:32].hex()
            if inner[:4].hex() == PREPARE_CONDITION:
                op["oracle"] = "0x" + inner[4 + 12:4 + 32].hex()
                op["question_id"] = "0x" + inner[36:68].hex()
                op["slots"] = int.from_bytes(inner[68:100], "big")
        ops.append(op)
    return ops
